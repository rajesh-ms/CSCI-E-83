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

from src.reporting import merge_reviews, run_analysis

ROOT = Path(__file__).resolve().parent
FINAL_NAME = "Rajesh_Singh_CSCI_E83_Final_Report"
SEED = 20260930
MODULES = ("source", "cohorts", "inference", "describe", "comparisons", "reporting")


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
    doc = new.new_notebook(metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
    cells = doc.cells
    hide = {"jupyter": {"source_hidden": True}, "tags": ["hide-input"]}
    md = lambda text: cells.append(new.new_markdown_cell(text))
    code = lambda text: cells.append(new.new_code_cell(text, metadata=hide.copy()))
    md("# Five years after FDA accelerated approval\n\n"
       "CSCI E-83 independent project · Rajesh Singh · CDER report as of September 30, 2026\n\n"
       "How often did the FDA grant traditional approval within five years of accelerated approval? "
       "I compared uses that received accelerated approval in 2000-2009 with those approved in 2010-2020. "
       "The distinction matters for policy analysts tracking these decisions: a drug that converted in year eight "
       "still had no resolution at year five.")
    code(f"""import base64, io, json, sys, types, zlib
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
from cder_five_year_study.reporting import run_analysis, report_text
from cder_five_year_study.describe import eda_figures
pdf = base64.b64decode('{file_b64}')
manifest = json.loads({json.dumps(manifest)!r})
reviews = json.loads({json.dumps(reviews)!r})
source, cohorts, eda, results = run_analysis(pdf, manifest, reviews, {SEED})
sections = report_text(results, eda)
figures = eda_figures(eda, cohorts['primary'])
def show_figure(name):
    buf = io.BytesIO()
    figures[name].savefig(buf, format='png', dpi=140)
    display(Image(data=buf.getvalue()))
display(Markdown(sections['intro']))""")
    md("## Which approvals counted?")
    code("display(Markdown(sections['audit']))\nshow_figure('annual_approvals')")
    md("## Outcomes at five years")
    code("display(Markdown(sections['risks']))\nshow_figure('five_year_outcomes')")
    md("### How long did FDA review and follow-up take?")
    code("display(Markdown(sections['timing']))\nshow_figure('resolution_intervals')")
    md("## Comparing the eras with the same mix of indications\n\n"
       "Oncology accounted for a larger share of approvals in the later era. To see how much that shift "
       "mattered, I compared the crude change with a standardized change that gives oncology the same "
       "weight in both eras.\n\n"
       "Each rate divides the number of conversions by all selected approvals in that group and era, "
       "including withdrawals and unresolved cases. I subtracted the earlier rate from the later rate "
       "within each group, then averaged the two changes using each group's share of the full cohort.")
    code("display(Markdown(sections['inference']))")
    md("### How likely was an increase?\n\nFor each group and era, *y* conversions among *n* approvals "
       "update a `Beta(a, b)` prior to a `Beta(a + y, b + n - y)` posterior. "
       "I drew 50,000 sets of conversion rates for each choice of prior and calculated the standardized "
       "change each time, keeping the group weights fixed.")
    code("display(Markdown(sections['bayes']))")
    md("### Comparing eras within each group\n\n"
       "I used a two-sided Fisher exact test for each group and Holm's adjustment for the two tests.")
    code("display(Markdown(sections['secondary']))\ndisplay(Markdown(sections['sensitivity']))")
    md("## Verification and limits")
    code("display(Markdown(sections['limitations']))")
    md("## Sources and reproducibility\n\n"
       "1. FDA, [September 2026 CDER accelerated approvals report](https://www.fda.gov/media/196973/download?attachment); "
       "[quarterly reports](https://www.fda.gov/drugs/nda-and-bla-approvals/accelerated-approvals).\n"
       "2. FDA, [Accelerated Approval](https://www.fda.gov/patients/fast-track-breakthrough-therapy-accelerated-approval-priority-review/accelerated-approval).\n"
       "3. Liu, Kesselheim and Cliff, [Clinical Benefit and Regulatory Outcomes of Cancer Drugs Receiving Accelerated Approval](https://doi.org/10.1001/jama.2024.2396), *JAMA* 331 (2024), 1471-1479. The authors studied cancer drugs. My comparison covers both CDER groups and follows regulatory decisions for five years.\n"
       "4. Stephen F. Elston, CSCI E-83 course notebooks: chapters 14 (resampling), 17 (categorical tests), 18 (Bayesian binomial models), and 22 (GLMs).\n\n"
       "The notebook includes the FDA report, review notes and analysis code. Once you install the project "
       "requirements, restart the kernel and run all cells in order. You can do this offline without the "
       f"other project files.\n\nRandom seed: `{SEED}`. PDF SHA-256: `{manifest['sha256']}`.")
    md("## Appendix: analysis code\n\nThe first calculation cell runs the Python code shown below. "
       "The last cell returns the results as JSON so you can compare runs.")
    for name in MODULES:
        md("### "+name+"\n\n```python\n"+sources[name].rstrip()+"\n```")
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
    for key in ("outcomes", "annual", "outliers", "checklist"):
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
""")
    html, _ = exporter.from_notebook_node(doc)
    (ROOT / (FINAL_NAME+".html")).write_text(html, encoding="utf-8")
    print(f"{result['n_primary']} primary units; executed {FINAL_NAME}.ipynb and exported HTML and tables.")


if __name__ == "__main__":
    build()
