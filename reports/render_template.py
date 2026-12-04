from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from reports.report_generator import deterministic_narrative


def render_summary(summary, narrative=None):
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=select_autoescape(["html"]),
    )
    return env.get_template("weekly.html").render(
        s=summary, narrative=narrative or deterministic_narrative(summary)
    )


def markdown_to_html(text):
    import html

    return "<p>" + html.escape(text or "") + "</p>"
