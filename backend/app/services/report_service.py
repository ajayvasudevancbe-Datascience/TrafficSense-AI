"""Report generation: PDF (ReportLab), Excel (openpyxl) and CSV exports."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import settings
from app.models import AgentRun, Dataset, ModelRun, PredictionRun, ReportRecord, RiskModelRun, RiskPredictionRecord
from app.services.accident_risk_service import accident_risk_analysis
from app.services.congestion_service import congestion_summary, classify_volume, compute_thresholds
from app.services.eda_service import build_charts, run_eda
from app.services.settings_service import get_thresholds


def _fmt(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def _latest_model_table(db, dataset_id: int) -> tuple[list[str], list[list[str]], bool]:
    runs = db.query(ModelRun).filter(ModelRun.dataset_id == dataset_id).order_by(ModelRun.id.desc()).limit(60).all()
    if not runs:
        return ["Model", "Horizon", "MAE", "RMSE", "R²", "Baseline?"], [], False
    horizons: dict[str, list[ModelRun]] = {}
    for r in runs:
        horizons.setdefault(r.horizon, []).append(r)
    rows: list[list[str]] = []
    for horizon, items in horizons.items():
        seen: set[str] = set()
        for r in items[:8]:
            if r.model_name in seen:
                continue
            seen.add(r.model_name)
            m = json.loads(r.metrics_json or "{}")
            rows.append([r.model_name, horizon, _fmt(m.get("mae")), _fmt(m.get("rmse")), _fmt(m.get("r2")), "yes" if r.is_baseline else ""])
    return ["Model", "Horizon", "MAE", "RMSE", "R²", "Baseline?"], rows, True


def _latest_prediction(db, dataset_id: int) -> dict[str, Any] | None:
    p = db.query(PredictionRun).filter(PredictionRun.dataset_id == dataset_id).order_by(PredictionRun.id.desc()).first()
    if not p:
        return None
    return {"horizon": p.horizon, "periods": p.periods, "points": json.loads(p.result_json or "[]")}


def _latest_agent_answer(db, dataset_id: int) -> str | None:
    run = db.query(AgentRun).filter(AgentRun.dataset_id == dataset_id).order_by(AgentRun.id.desc()).first()
    return run.answer if run else None


def _risk_evidence(db, dataset_id: int) -> tuple[list[RiskModelRun], list[RiskPredictionRecord]]:
    models = []
    for kind in ("congestion", "road_risk"):
        model = db.query(RiskModelRun).filter(RiskModelRun.model_type == kind).order_by(RiskModelRun.id.desc()).first()
        if model:
            models.append(model)
    latest = db.query(RiskPredictionRecord).filter(RiskPredictionRecord.dataset_id == dataset_id).order_by(RiskPredictionRecord.id.desc()).first()
    records = db.query(RiskPredictionRecord).filter(RiskPredictionRecord.dataset_id == dataset_id, RiskPredictionRecord.batch_id == latest.batch_id).all() if latest else []
    return models, records


def generate_report(db, dataset: Dataset, df, mapping: dict[str, Any], kind: str) -> ReportRecord:
    kind = kind.lower()
    if kind not in ("pdf", "xlsx", "csv"):
        raise ValueError("Report kind must be pdf, xlsx or csv.")
    settings.ensure_dirs()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = f"TrafficSense_{dataset.id}_{kind}_{stamp}"
    if kind == "pdf":
        path = settings.reports_dir / f"{base}.pdf"
        _write_pdf(path, db, dataset, df, mapping)
    elif kind == "xlsx":
        path = settings.reports_dir / f"{base}.xlsx"
        _write_xlsx(path, db, dataset, df, mapping)
    else:
        path = settings.reports_dir / f"{base}.csv"
        _write_csv(path, df, mapping)
    record = ReportRecord(dataset_id=dataset.id, kind=kind, filename=path.name, path=str(path))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


# ----------------------------------------------------------------- PDF
def _write_pdf(path: Path, db, dataset: Dataset, df, mapping: dict[str, Any]) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    eda = run_eda(df, mapping)
    low_pct, high_pct = get_thresholds(db)
    try:
        cong = congestion_summary(df, mapping, low_pct, high_pct)
    except Exception:  # noqa: BLE001
        cong = None
    accident = accident_risk_analysis(df, mapping)
    risk_models, risk_records = _risk_evidence(db, dataset.id)
    header_style = styles["Heading2"]
    body_style = styles["BodyText"]
    story: list[Any] = []

    def table(data: list[list[Any]], col_widths: list[float] | None = None) -> Table:
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2a4d")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d3e0")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f6fb")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return t

    story.append(Paragraph("TrafficSense AI — Traffic Analysis Report", styles["Title"]))
    story.append(Paragraph(f"Dataset: {dataset.name} (source: {'sample data — synthetic, not live traffic' if dataset.source == 'sample' else 'uploaded dataset'})", body_style))
    story.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · Dataset ID {dataset.id}", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Dataset summary", header_style))
    story.append(table([["Field", "Value"], ["Rows", _fmt(len(df))], ["Columns", _fmt(len(df.columns))], ["Columns list", ", ".join(map(str, df.columns))[:400]]]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("2. Exploratory data analysis", header_style))
    if eda.get("target"):
        t = eda["target"]
        story.append(
            Paragraph(
                f"Traffic volume ({t.get('column')}): mean {_fmt(t.get('mean'))}, median {_fmt(t.get('median'))}, min {_fmt(t.get('min'))}, max {_fmt(t.get('max'))}, std {_fmt(t.get('std'))}.",
                body_style,
            )
        )
    story.append(Paragraph(f"Missing values: {sum(1 for v in eda['missing'].values() if v['count'] > 0)} columns contain missing data. Duplicate rows: {eda['duplicates']}.", body_style))
    if eda.get("outliers"):
        rows = [["Numeric column", "Outliers (IQR)", "Lower", "Upper"]]
        for col, o in eda["outliers"].items():
            rows.append([col, f"{o['count']} ({o['pct']}%)", _fmt(o["lower"]), _fmt(o["upper"])])
        story.append(table(rows))
    if eda.get("correlations", {}).get("top_pairs"):
        rows = [["Column A", "Column B", "Correlation"]]
        for p in eda["correlations"]["top_pairs"][:6]:
            rows.append([p["a"], p["b"], _fmt(p["correlation"])])
        story.append(Spacer(1, 4))
        story.append(table(rows))
    story.append(Spacer(1, 10))

    charts = build_charts(df, mapping, settings.charts_dir, prefix=f"report_{dataset.id}")
    for cp in charts[:3]:
        try:
            story.append(RLImage(cp, width=165 * mm, height=82 * mm, kind="proportional"))
            story.append(Spacer(1, 6))
        except Exception:  # noqa: BLE001
            pass

    story.append(Paragraph("3. Congestion analysis", header_style))
    if cong:
        rows = [["Band", "Records", "Share (%)"]]
        for d in cong["distribution"]:
            rows.append([d["band"], d["count"], d["pct"]])
        story.append(Paragraph(f"Thresholds from the dataset's own volume distribution: Low ≤ {_fmt(cong['thresholds']['low'])} (P{int(low_pct)}), Medium ≤ {_fmt(cong['thresholds']['high'])} (P{int(high_pct)}), High above.", body_style))
        story.append(table(rows))
        if cong.get("by_location"):
            rows = [["Location", "Records", "Mean volume", "High share (%)"]]
            for loc in cong["by_location"][:8]:
                rows.append([loc["location"], loc["records"], _fmt(loc["mean_volume"]), loc["high_share_pct"]])
            story.append(table(rows))
    else:
        story.append(Paragraph("Congestion could not be computed for this dataset.", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("4. Machine learning model comparison", header_style))
    hdr, rows, has = _latest_model_table(db, dataset.id)
    if has:
        story.append(table([hdr] + rows))
        story.append(Paragraph("Models are trained on a chronological split (the most recent 20% is held out). Every metric is measured on that holdout, and a naive lag baseline is reported alongside for comparison.", body_style))
    else:
        story.append(Paragraph("No model has been trained on this dataset yet — train one on the Traffic Prediction page.", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("5. Prediction results", header_style))
    pred = _latest_prediction(db, dataset.id)
    if pred and pred["points"]:
        rows = [["Timestamp", "Predicted volume"]]
        for pt in pred["points"][:24]:
            rows.append([str(pt.get("timestamp")), _fmt(pt.get("predicted_volume"))])
        story.append(Paragraph(f"Latest forecast — {pred['horizon']} mode, {pred['periods']} points.", body_style))
        story.append(table(rows))
    else:
        story.append(Paragraph("No forecast has been saved for this dataset yet.", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6. Accident risk", header_style))
    if accident.get("status") == "available":
        m = accident["metrics"]
        story.append(
            Paragraph(
                f"Accident-risk classifier trained on '{accident['label_column']}' — accuracy {m['accuracy']}, F1 {m['f1']}, ROC AUC {m.get('roc_auc')}. {accident['statement']}",
                body_style,
            )
        )
    else:
        story.append(Paragraph(f"Unavailable: {accident.get('reason', '')} {accident.get('statement', '')}", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("7. Traffic risk intelligence", header_style))
    if risk_models:
        rows = [["Model", "Algorithm", "Accuracy", "Precision", "Recall", "F1", "Train", "Test", "Training source"]]
        for model in risk_models:
            metrics = json.loads(model.metrics_json or "{}")
            rows.append([model.model_name, model.algorithm, _fmt(metrics.get("accuracy")), _fmt(metrics.get("precision")), _fmt(metrics.get("recall")), _fmt(metrics.get("f1")), model.train_samples, model.test_samples, model.training_source])
        story.append(table(rows))
    else:
        story.append(Paragraph("No risk classifier has been trained yet.", body_style))
    if risk_records:
        distribution = [[label, sum(r.predicted_risk == label for r in risk_records)] for label in ("Low", "Medium", "High")]
        story.append(Paragraph(f"Latest saved prediction batch: {len(risk_records)} records. The score and categories below are model predictions; they are not observed accident counts.", body_style))
        story.append(table([["Predicted risk", "Records"], *distribution]))
    else:
        story.append(Paragraph("No saved risk prediction batch exists for this dataset.", body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("8. AI explanation", header_style))
    answer = _latest_agent_answer(db, dataset.id)
    if answer:
        story.append(Paragraph(answer.replace("\n", "<br/>")[:3000], body_style))
    else:
        story.append(Paragraph("No AI agent explanation has been recorded for this dataset yet. Run the AI Agent to add one.", body_style))

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    doc.build(story)


# ----------------------------------------------------------------- XLSX
def _write_xlsx(path: Path, db, dataset: Dataset, df, mapping: dict[str, Any]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    bold = Font(bold=True)
    header_fill = PatternFill("solid", fgColor="0F2A4D")

    ws = wb.active
    ws.title = "Summary"
    ws.append(["Field", "Value"])
    ws.append(["Dataset", dataset.name])
    ws.append(["Source", "sample data (synthetic)" if dataset.source == "sample" else "upload"])
    ws.append(["Rows", int(len(df))])
    ws.append(["Columns", ", ".join(map(str, df.columns))])
    ws.append(["Generated", datetime.now(timezone.utc).isoformat()])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = header_fill

    eda = run_eda(df, mapping)
    ws = wb.create_sheet("EDA")
    ws.append(["Numeric column", "count", "mean", "std", "min", "25%", "50%", "75%", "max"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for col, s in eda.get("describe", {}).items():
        ws.append([col, s.get("count"), s.get("mean"), s.get("std"), s.get("min"), s.get("25%"), s.get("50%"), s.get("75%"), s.get("max")])

    ws = wb.create_sheet("Missing & Outliers")
    ws.append(["Column", "Missing", "Missing %", "Outliers", "Outlier %"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for col, m in eda.get("missing", {}).items():
        o = eda.get("outliers", {}).get(col, {})
        ws.append([col, m["count"], m["pct"], o.get("count", ""), o.get("pct", "")])

    ws = wb.create_sheet("Correlations")
    ws.append(["Column A", "Column B", "Correlation"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for p in eda.get("correlations", {}).get("top_pairs", []):
        ws.append([p["a"], p["b"], p["correlation"]])

    ws = wb.create_sheet("Congestion")
    try:
        low_pct, high_pct = get_thresholds(db)
        cong = congestion_summary(df, mapping, low_pct, high_pct)
        ws.append(["Band", "Records", "Share %"])
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
        for d in cong["distribution"]:
            ws.append([d["band"], d["count"], d["pct"]])
        ws.append([])
        ws.append(["Location", "Records", "Mean volume", "High share %"])
        ws.append(["thresholds", cong["thresholds"]["low"], cong["thresholds"]["high"], ""])
        for loc in cong.get("by_location", []):
            ws.append([loc["location"], loc["records"], loc["mean_volume"], loc["high_share_pct"]])
    except Exception:  # noqa: BLE001
        ws.append(["Congestion could not be computed for this dataset"])

    hdr, rows, has = _latest_model_table(db, dataset.id)
    ws = wb.create_sheet("Model comparison")
    ws.append(hdr)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for r in rows:
        ws.append(r)

    ws = wb.create_sheet("Predictions")
    pred = _latest_prediction(db, dataset.id)
    ws.append(["Timestamp", "Predicted volume"])
    if pred:
        for pt in pred["points"]:
            ws.append([str(pt.get("timestamp")), pt.get("predicted_volume")])

    ws = wb.create_sheet("Accident risk")
    acc = accident_risk_analysis(df, mapping)
    if acc.get("status") == "available":
        ws.append(["Metric", "Value"])
        for k, v in acc["metrics"].items():
            ws.append([k, v])
        ws.append([])
        ws.append(["Statement", acc["statement"]])
    else:
        ws.append(["Status", "unavailable"])
        ws.append(["Reason", acc.get("reason", "")])

    risk_models, risk_records = _risk_evidence(db, dataset.id)
    ws = wb.create_sheet("Traffic risk")
    ws.append(["Model", "Algorithm", "Accuracy", "Precision", "Recall", "F1", "Train samples", "Test samples", "Training source", "Last training date"])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for model in risk_models:
        metrics = json.loads(model.metrics_json or "{}")
        ws.append([model.model_name, model.algorithm, metrics.get("accuracy"), metrics.get("precision"), metrics.get("recall"), metrics.get("f1"), model.train_samples, model.test_samples, model.training_source, model.created_at.isoformat() if model.created_at else ""])
    ws.append([])
    ws.append(["Latest prediction road", "Predicted congestion", "Predicted risk", "Risk score", "Observed volume", "Observed congestion", "Volume alert", "Abnormal traffic"])
    for c in ws[ws.max_row]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), header_fill
    for record in risk_records:
        ws.append([record.road_name, record.predicted_congestion, record.predicted_risk, record.road_risk_score, record.actual_volume, record.actual_congestion, record.volume_alert, record.abnormal_traffic])

    wb.save(path)


# ----------------------------------------------------------------- CSV
def _write_csv(path: Path, df, mapping: dict[str, Any]) -> None:
    """Export the dataset with congestion bands (computed from its own distribution)."""
    out = df.copy()
    if "traffic_volume" in out.columns:
        vals = pd.to_numeric(out["traffic_volume"], errors="coerce")
        thr = compute_thresholds(vals.dropna(), 50.0, 85.0)
        out["congestion_band"] = classify_volume(vals, thr)
    out.to_csv(path, index=False, quoting=csv.QUOTE_MINIMAL)

