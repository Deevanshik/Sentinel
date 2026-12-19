
import json

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import database_connection
from app.services.security_scan_service import run_security_scan


router = APIRouter(
    prefix="/security",
    tags=["Security"]
)


@router.post("/scans")
async def trigger_security_scan():

    return await run_security_scan()


@router.get("/scans")
def list_security_scans(
    limit: int = Query(default=20, ge=1, le=100)
):

    with database_connection() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM security_scans
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        scans = []

        for row in rows:

            scan = dict(row)

            scan["summary"] = json.loads(
                scan.pop("summary_json") or "{}"
            )

            scans.append(scan)

        return {
            "count": len(scans),
            "scans": scans
        }


@router.get("/scans/{scan_id}")
def get_security_scan(scan_id: str):

    with database_connection() as conn:

        scan = conn.execute(
            """
            SELECT *
            FROM security_scans
            WHERE id = ?
            """,
            (scan_id,)
        ).fetchone()

        if not scan:
            raise HTTPException(
                status_code=404,
                detail="Security scan not found"
            )

        findings = conn.execute(
            """
            SELECT
                sf.*,
                r.name AS resource_name,
                r.external_id AS container_id
            FROM security_findings sf
            LEFT JOIN resources r
                ON sf.resource_id = r.id
            WHERE sf.scan_id = ?
            ORDER BY
                CASE sf.severity
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                    ELSE 5
                END,
                sf.detected_at DESC
            """,
            (scan_id,)
        ).fetchall()

        scan_data = dict(scan)

        scan_data["summary"] = json.loads(
            scan_data.pop("summary_json") or "{}"
        )

        finding_results = []

        for row in findings:

            finding = dict(row)

            finding["evidence"] = json.loads(
                finding.pop("evidence_json") or "{}"
            )

            finding_results.append(finding)

        return {
            "scan": scan_data,
            "findings": finding_results
        }
