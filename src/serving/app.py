from __future__ import annotations

import csv
import io
import os
from typing import Any

from flask import Flask, Response, jsonify, render_template, request

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.serving.mongo_repository import PyMongoRepository, Repository


def _filters() -> dict[str, str]:
    return {
        key: request.args.get(key, "")
        for key in (
            "q",
            "prediction",
            "riskLevel",
            "Contract",
            "InternetService",
            "PaymentMethod",
        )
    }


def create_app(repository: Repository | None = None) -> Flask:
    """Tao Flask app; mac dinh ket noi MongoDB ma Compass dang quan ly."""

    app = Flask(__name__)
    active_repository = repository or PyMongoRepository(
        uri=os.environ.get("MONGO_URI", "mongodb://localhost:27017"),
        database=os.environ.get("MONGO_DATABASE", "customer_churn"),
    )

    @app.get("/")
    def dashboard() -> str:
        return render_template("index.html")

    @app.get("/api/runs")
    def runs() -> Response:
        return jsonify({"items": active_repository.list_runs()})

    @app.get("/api/runs/<run_id>/summary")
    def summary(run_id: str) -> Response | tuple[Response, int]:
        value = active_repository.get_summary(run_id)
        if value is None:
            return jsonify({"error": "Khong tim thay runId"}), 404
        return jsonify(value)

    @app.get("/api/runs/<run_id>/customers")
    def customers(run_id: str) -> Response:
        items = active_repository.search_customers(run_id, _filters())
        return jsonify({"runId": run_id, "count": len(items), "items": items})

    @app.get("/api/runs/<run_id>/customers.csv")
    def customers_csv(run_id: str) -> Response:
        items = active_repository.search_customers(run_id, _filters())
        fieldnames = [
            column
            for column in PREDICTION_DETAIL_COLUMNS
            if column != "featureSnapshot"
        ]
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(items)
        return Response(
            output.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{run_id}-customers.csv"'
            },
        )

    return app


def main() -> None:
    app = create_app()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)


if __name__ == "__main__":
    main()
