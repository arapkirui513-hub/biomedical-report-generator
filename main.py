import os
import sqlite3
from datetime import date

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from render import build_html, get_all_reports, render_pdf
from report_queries import get_report_data


DB_PATH = "report.db"
REPORTS_DIR = "reports"
class ReportRequest(BaseModel):
    force: bool = False


app = FastAPI(
    title="Biomedical Equipment Report Generator",
    version="1.0.0",
)


def init_reports_table():
    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    conn.commit()
    conn.close()


def reserve_report_id() -> int:
    """
    Insert a placeholder report row to reserve its ID.
    The path is filled after the PDF is successfully rendered.
    """
    conn = sqlite3.connect(DB_PATH)

    cursor = conn.execute(
        """
        INSERT INTO reports (path, created_at)
        VALUES (?, ?)
        """,
        (None, date.today().isoformat()),
    )

    report_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return report_id


def update_report_path(report_id: int, path: str):
    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        UPDATE reports
        SET path = ?
        WHERE id = ?
        """,
        (path, report_id),
    )

    conn.commit()
    conn.close()


def delete_report(report_id: int):
    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        DELETE FROM reports
        WHERE id = ?
        """,
        (report_id,),
    )

    conn.commit()
    conn.close()


def get_report(report_id: int):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    row = conn.execute(
        """
        SELECT id, path, created_at
        FROM reports
        WHERE id = ?
        """,
        (report_id,),
    ).fetchone()

    conn.close()

    return dict(row) if row else None


def get_todays_report():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    row = conn.execute(
        """
        SELECT id, path, created_at
        FROM reports
        WHERE created_at = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (date.today().isoformat(),),
    ).fetchone()

    conn.close()

    return dict(row) if row else None

@app.on_event("startup")
def startup():
    init_reports_table()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/reports")
async def create_report(request: ReportRequest = ReportRequest()):
    if not request.force:
        existing_report = get_todays_report()

        if existing_report is not None:
            return JSONResponse(
                status_code=200,
                content={
                    "id": existing_report["id"],
                    "file": f"/reports/{existing_report['id']}/file",
                },
            )

    report_id = reserve_report_id()

    output_path = os.path.join(
        REPORTS_DIR,
        f"{report_id}.pdf",
    )

    try:
        data = get_report_data(DB_PATH)
        data["all_reports"] = get_all_reports(DB_PATH)

        html = build_html(data)

        await run_in_threadpool(
            render_pdf,
            html,
            output_path
        )

        update_report_path(
            report_id,
            output_path,
        )

        return JSONResponse(
            status_code=201,
            content={
                "id": report_id,
                "file": f"/reports/{report_id}/file",
            },
        )

    except Exception as exc:
        print(f"REPORT GENERATION ERROR: {type(exc).__name__}: {exc}")
        if os.path.exists(output_path):
            os.remove(output_path)
        delete_report(report_id)
        raise HTTPException(
            status_code=500,
            detail="Failed to generate report",
        )


@app.get("/reports/{report_id}")
def get_report_metadata(report_id: int):
    report = get_report(report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found",
        )

    return {
        "id": report["id"],
        "created_at": report["created_at"],
        "file": f"/reports/{report_id}/file",
    }


@app.get("/reports/{report_id}/file")
def download_report(report_id: int):
    report = get_report(report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found",
        )

    if not report["path"] or not os.path.isfile(report["path"]):
        raise HTTPException(
            status_code=404,
            detail="Report file missing on disk",
        )

    return FileResponse(
        path=report["path"],
        media_type="application/pdf",
        filename=f"{report_id}.pdf",
    )







