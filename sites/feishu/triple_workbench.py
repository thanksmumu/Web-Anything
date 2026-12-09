"""Feishu Triple-Surface Live Synced Workbench (/triple)."""

from __future__ import annotations

from flask import Blueprint, render_template

triple_bp = Blueprint("triple", __name__)


@triple_bp.route("/triple")
@triple_bp.route("/multi")
def triple_workbench():
    return render_template("triple_workbench.html")
