"""Rebuild the final report and supporting tables from the frozen source."""

import base64
import csv
import json
from pathlib import Path
import tempfile
import zlib

import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter

from src.reporting import run_analysis

ROOT = Path(__file__).resolve().parent
FINAL_NAME = "Rajesh_Singh_CSCI_E83_Final_Report"
SEED = 20260930
# Dependency order is also the reading order of the source appendix.
MODULES = {
    "source": "Extract and audit the FDA report",
    "cohorts": "Select uses and determine the five-year outcome",
    "inference": "Estimate changes and uncertainty",
    "describe": "Summarize approval histories and select checks",
    "comparisons": "Compare models and alternative cohorts",
    "figures": "Draw figures and describe them in text",
    "reporting": "Validate the evidence and assemble the findings",
}


def run_notebook(notebook, directory):
    return NotebookClient(notebook, kernel_name="python3", timeout=240, allow_errors=False).execute(cwd=str(directory))


def _csv(path, rows, fields=()):
    keys = list(dict.fromkeys([*fields, *(k for row in rows for k in row)]))
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=keys)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list, tuple)) else v
                             for k, v in r.items()})


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False)+"\n", encoding="utf-8")


def notebook_template(pdf, manifest, reviews):
    new = nbformat.v4
    sources = {m: (ROOT / "src" / (m+".py")).read_text(encoding="utf-8") for m in MODULES}
    encoded = base64.b64encode(zlib.compress(json.dumps(sources).encode("utf-8"), 9)).decode("ascii")
    file_b64 = base64.b64encode(pdf).decode("ascii")
    doc = new.new_notebook(metadata={"title": "Five years after FDA accelerated approval",
                                    "kernelspec": {"name": "python3", "display_name": "Python 3",
                                                   "language": "python"}})
    cells = doc.cells
    hide = {"jupyter": {"source_hidden": True}, "tags": ["hide-input"]}

    def md(text):
        cells.append(new.new_markdown_cell(text))

    def code(text):
        cells.append(new.new_code_cell(text, metadata=hide.copy()))

    def section(name, figure=None):
        text = f"display(Markdown(sections[{name!r}]))"
        if figure:
            text += f"\nshow_figure({figure!r})"
        code(text)

    md("# Five years after FDA accelerated approval\n\n"
       "Rajesh Singh  \n"
       "CSCI E-83: Foundations of Data Science II  \n"
       "Graduate Independent Project | December 17, 2026  \n"
       "Data source: FDA CDER Accelerated Approvals Report, as of September 30, 2026\n\n"
       "## Executive summary")
    # Keep the large offline payload out of the calculation cells and source listings.
    code(f"""# Offline inputs: report, manifest, annotations and the modules listed in Appendix B.
import base64, io, json, sys, types, zlib
from IPython.display import display, Markdown, Image
import matplotlib
matplotlib.use('Agg')
package = types.ModuleType('cder_five_year_study')
package.__path__ = []
sys.modules[package.__name__] = package
module_text = json.loads(zlib.decompress(base64.b64decode('{encoded}')))
for name, text in module_text.items():
    mod = types.ModuleType(package.__name__ + '.' + name)
    mod.__package__ = package.__name__
    sys.modules[mod.__name__] = mod
    exec(compile(text, '<embedded ' + name + '.py>', 'exec'), mod.__dict__)
pdf = base64.b64decode('{file_b64}')
manifest = json.loads({json.dumps(manifest)!r})
reviews = json.loads({json.dumps(reviews)!r})""")
    analysis_code = f"""from cder_five_year_study.reporting import run_analysis, report_text
from cder_five_year_study.figures import report_figures

source, cohorts, eda, results = run_analysis(pdf, manifest, reviews, seed={SEED})
sections = report_text(results, eda)
figures = report_figures(eda, cohorts['primary'], results)


def show_figure(name):
    figure, description = figures[name]
    buf = io.BytesIO()
    figure.savefig(buf, format='png', dpi=140)
    display(Image(data=buf.getvalue(), alt=description))"""
    code(analysis_code + "\n\ndisplay(Markdown(sections['intro']))")
    md("## Data preparation and audit")
    section("audit")
    md("## What changed between eras?\n\n### Repeated records and the choice of unit")
    section("coverage", "annual_approvals")
    md("### The share of oncology uses")
    section("composition", "therapy_mix")
    md("### Outcomes on the fifth anniversary")
    section("risks", "five_year_outcomes")
    md("### Why look inside the non-oncology group?")
    section("mix", "other_mix")
    md("### Decisions after the five-year cutoff")
    section("follow_up")
    md("### Review time and time to a decision")
    section("timing", "resolution_intervals")
    md("## Inference: adjusting for the oncology share\n\n"
       "For each use, the question was whether it had converted by year five. Withdrawals and unresolved "
       "cases stayed in the denominator. I subtracted the earlier conversion rate from the later rate "
       "within each therapeutic group. To give oncology the same weight in both eras, I averaged the "
       "two changes using each group's share of all selected uses [4].\n\n"
       "### Bootstrap intervals and permutation test")
    section("inference")
    md("### How do the Bayesian estimates compare?\n\n"
       "I modeled each group's conversion rate separately in each era. Under the binomial model, "
       "*y* conversions among *n* uses update an independent `Beta(a,b)` prior to a `Beta(a+y,b+n-y)` "
       "posterior. For each choice of prior, I drew 50,000 sets of four rates and calculated the "
       "standardized change each time using the same weights as in the bootstrap.")
    section("bayes", "uncertainty")
    md("### Separate group tests and an interaction model\n\n"
       "With so few conversions outside oncology in the later era, I used a two-sided Fisher exact test "
       "to compare eras within each group. I applied Holm's adjustment to the two secondary tests [4].")
    section("secondary")
    md("### How much did record selection matter?")
    section("sensitivity", "sensitivity")
    md("## Limitations")
    section("limitations")
    md("## Conclusions")
    section("conclusion")
    md("## Sources and reproducibility\n\n"
       "1. FDA, [September 2026 CDER accelerated approvals report](https://www.fda.gov/media/196973/download?attachment); "
       "[quarterly reports](https://www.fda.gov/drugs/nda-and-bla-approvals/accelerated-approvals).\n"
       "2. FDA, [Accelerated Approval](https://www.fda.gov/patients/fast-track-breakthrough-therapy-accelerated-approval-priority-review/accelerated-approval).\n"
       "3. Liu, Kesselheim and Cliff, [Clinical Benefit and Regulatory Outcomes of Cancer Drugs Receiving Accelerated Approval](https://doi.org/10.1001/jama.2024.2396), *JAMA* 331 (2024), 1471-1479. Liu and colleagues studied cancer drugs. I followed FDA decisions for five years across both oncology and non-oncology uses.\n"
       "4. Stephen F. Elston, CSCI E-83 course notebooks: chapters 3 and 5 (exploration and perception), "
       "14 (resampling), 15 (multiple tests), 17 (categorical tests), 18 (Bayesian models) and 22 (GLMs and AIC).\n\n"
       "You can read the results without running any code. The notebook contains the dated FDA report, "
       "review notes and analysis code. To rerun it offline, use Python 3.13 with pdfplumber, NumPy, "
       "SciPy, statsmodels, matplotlib and a Jupyter Python kernel. Restart the kernel and run all "
       "cells in order.\n\n"
       f"Seed: `{SEED}`. PDF SHA-256: `{manifest['sha256']}`.")
    md("## Appendix A. FDA action-document checks\n\n"
       "Each source ID points to a row in the September PDF. For example, p14-r07 is the seventh "
       "approval on page 14. The links lead to the supporting documents. Rerunning the notebook "
       "uses the saved notes without reopening those documents.")
    section("evidence")
    md("## Appendix B. Source code\n\n"
       "The analysis starts with the calls below. The first code cell supplies the PDF, its manifest, "
       "the review notes and the Python modules listed here. The last script builds the notebook and "
       "HTML report. You can rerun the notebook without that script or the project directory.\n\n"
       f"```python\n{analysis_code}\n```")
    for name, description in MODULES.items():
        md(f"### {description} ({name}.py)\n\n```python\n{sources[name].rstrip()}\n```")
    builder = Path(__file__).read_text(encoding="utf-8").rstrip()
    md(f"### Build the notebook, HTML and data exports (build_report.py)\n\n````python\n{builder}\n````")
    code("display({'application/json': results, 'text/plain': 'Machine-readable September results (JSON).'}, raw=True)")
    return doc


def build():
    import pandas as pd

    manifest = json.loads((ROOT / "data/source/cder_aa_2026-09-30.manifest.json").read_text(encoding="utf-8"))
    pdf = (ROOT / "data/source" / manifest["file"]).read_bytes()
    review_path = ROOT / "data/verification.csv"
    reviews = []
    if review_path.exists():
        with review_path.open(encoding="utf-8-sig", newline="") as src:
            reviews = list(csv.DictReader(src))
    source, cohorts, eda, result = run_analysis(pdf, manifest, reviews, SEED)
    notebook = notebook_template(pdf, manifest, reviews)
    with tempfile.TemporaryDirectory() as work:
        doc = run_notebook(notebook, Path(work))
    nbformat.validate(doc)
    evidence = next(o.data["application/json"] for o in doc.cells[-1].outputs if "application/json" in o.get("data", {}))
    if evidence != json.loads(json.dumps(result, allow_nan=False)):
        raise ValueError("Isolated notebook output disagrees with the project modules")
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    for key in ("raw_rows", "records", "exclusions", "duplicates"):
        _csv(out / (key+".csv"), source[key], ("source_id",))
    for key in ("eligible", "primary", "products", "window", "oncology"):
        _csv(out / (key+".csv"), cohorts[key], ("source_id",))
    _csv(out / "ties.csv", cohorts["ties"], ("cohort", "unit_key", "selected_source_id"))
    for key in ("outcomes", "annual", "other_mix", "follow_up", "outliers", "checklist"):
        _csv(out / (key+".csv"), eda[key])
    _json(out / "analysis_summary.json", result)
    # Verify the reported four-cell counts using a second tabulation of the exported CSV.
    selected = pd.read_csv(out / "primary.csv")
    grouped = selected.groupby(["therapy","era"]).converted5.agg(["sum","count"])
    cells = [list(map(int, grouped.loc[(g,e)])) for g in ("oncology","other") for e in ("early","late")]
    if cells != result["tables"]["primary"]:
        raise ValueError("Exported units disagree with reported primary counts")
    nbformat.write(doc, ROOT / (FINAL_NAME+".ipynb"))
    # This reading copy contains static tables and figures; the lab template's
    # default script blocks otherwise request CDN assets even when unused.
    exporter = HTMLExporter(template_name="lab", exclude_input=True, raw_template="""
{% extends 'lab/index.html.j2' %}
{% block html_head_js %}{% endblock %}
{% block html_head_js_mathjax %}{% endblock %}
{% block html_head_js_mermaidjs %}{% endblock %}
{% block html_head_css %}
<style>
main {max-width: 980px; margin: auto; font-variant-numeric: tabular-nums;}
main .jp-RenderedHTMLCommon p, main .jp-RenderedMarkdown p {max-width: 83ch; line-height: 1.65;}
main .jp-RenderedHTMLCommon h2 {color: #21496c; border-bottom: 1px solid #b8cad6; padding-bottom: .35em;}
main .jp-RenderedHTMLCommon table {font-size: .95em;}
main .jp-RenderedHTMLCommon th {background: #e7eff4; color: #183754;}
main .jp-RenderedHTMLCommon td, main .jp-RenderedHTMLCommon th {padding: .55em .75em;}
main .jp-RenderedHTMLCommon td:first-child {white-space: nowrap;}
main .jp-RenderedHTMLCommon pre {white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.45;}
main .jp-RenderedImage img {max-width: 100%; height: auto;}
@media print {main img, main tr {break-inside: avoid;} main h2, main h3 {break-after: avoid;}}
</style>
{% endblock html_head_css %}
{% block data_png scoped %}
<div class="jp-RenderedImage jp-OutputArea-output">
<img src="data:image/png;base64,{{ output.data['image/png'] }}" alt="{{ output.metadata['image/png']['alt'] | escape_html }}">
</div>
{% endblock data_png %}
""")
    html, _ = exporter.from_notebook_node(doc)
    (ROOT / (FINAL_NAME+".html")).write_text(html, encoding="utf-8")
    print(f"{result['n_primary']} primary units; executed {FINAL_NAME}.ipynb and exported HTML and tables.")


if __name__ == "__main__":
    build()
