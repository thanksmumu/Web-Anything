/**
 * Zero-dependency helper for loading WebAnything's 0-LLM Full-mode pre-scan context
 * (`evidence/web_graph/graph.json`, `coverage_report.json`, `risk_gates.json`) into the
 * Coupled Explorer+Builder prompt while keeping JIT task-grounded mode untouched.
 */

import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export function loadPrescanContext(evidenceRoot) {
  const graphDir = path.join(evidenceRoot, "web_graph");
  const graphPath = path.join(graphDir, "graph.json");
  if (!existsSync(graphPath)) return null;
  try {
    const graph = JSON.parse(readFileSync(graphPath, "utf8"));
    const riskPath = path.join(graphDir, "risk_gates.json");
    const covPath = path.join(graphDir, "coverage_report.json");
    const riskGates = existsSync(riskPath) ? JSON.parse(readFileSync(riskPath, "utf8")) : null;
    const coverage = existsSync(covPath) ? JSON.parse(readFileSync(covPath, "utf8")) : null;
    const templates = Array.isArray(graph.templates) ? graph.templates : [];
    const lines = [
      "Pre-scanned 0-LLM Web Site Map & Risk Gates (DSW-Hybrid Full-Mode Accelerator):",
      `- Graph manifest: ${graphPath} (${templates.length} deduplicated route families, ${(graph.edges || []).length} edges).`,
      "- These public routes, screenshots, assets, and inline SVG bundles (*.svgs.json) are ALREADY captured under evidence/authorized-browser-export/routes/. Do NOT waste turns mechanically re-crawling them; jump straight into building and revisit the live source only on demand for interactive details or uncaptured gaps.",
    ];
    for (const tpl of templates.slice(0, 18)) {
      const authNote = tpl.auth_redirect_detected ? " [AUTH_GATED]" : "";
      lines.push(
        `  * ${tpl.template_id} ${tpl.activity || "/"} (${tpl.title_hint || ""}${authNote}) — svgs=${tpl.inline_svg_count ?? 0}, screenshot=${tpl.sample_screenshot || "none"}`,
      );
    }
    if (coverage && Array.isArray(coverage.auth_gated_routes) && coverage.auth_gated_routes.length > 0) {
      lines.push(
        `- Auth-gated routes (${coverage.auth_gated_routes.length}): ${coverage.auth_gated_routes.map((r) => r.canonical_local_route || r.requested_url).slice(0, 8).join(", ")}. Do NOT mistake login walls for page content.`,
      );
    }
    if (riskGates && Array.isArray(riskGates.risk_gates) && riskGates.risk_gates.length > 0) {
      lines.push(
        `- Risk gates (${riskGates.risk_gates.length}, policy=sandbox_bold, see ${riskPath}): implement each irreversible upstream control below as a working local SQLite reversible sandbox action (restored by /_reset):`,
      );
      for (const gate of riskGates.risk_gates.slice(0, 12)) {
        lines.push(`  * [${gate.category}] ${gate.route} -> "${gate.label}" (${gate.element_id})`);
      }
    }
    return lines.join("\n");
  } catch {
    return null;
  }
}

export function buildPrescanPromptSection(evidenceRoot, { taskGrounded = false } = {}) {
  if (taskGrounded) return "";
  const block = loadPrescanContext(evidenceRoot);
  return block ? `\n${block}\n` : "";
}
