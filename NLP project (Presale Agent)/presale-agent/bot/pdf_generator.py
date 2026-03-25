import os
import tempfile
from datetime import datetime
import markdown
from weasyprint import HTML, CSS


def generate_pdf(proposal_md: str, session_id: str) -> str:
    today = datetime.now().strftime("%d.%m.%Y")
    proposal_with_date = proposal_md + f"\n\n---\n*Документ сформирован: {today}*"

    html_content = markdown.markdown(
        proposal_with_date,
        extensions=["tables", "nl2br"]
    )

    full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;500;700&display=swap');

body {{
    font-family: 'Roboto', 'Helvetica Neue', sans-serif;
    font-size: 12px;
    font-weight: 300;
    color: #1a2035;
    padding: 28px 36px;
    line-height: 1.7;
}}
h1 {{
    font-size: 20px;
    font-weight: 700;
    color: #0d1b3e;
    border-bottom: 3px solid #0d1b3e;
    padding-bottom: 8px;
    margin-bottom: 18px;
    letter-spacing: 0.3px;
}}
h2 {{
    font-size: 13px;
    font-weight: 500;
    color: #0d1b3e;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    margin-top: 22px;
    margin-bottom: 8px;
    padding-left: 8px;
    border-left: 3px solid #0d1b3e;
}}
h3 {{
    font-size: 12px;
    font-weight: 500;
    color: #0d1b3e;
    margin-top: 14px;
    margin-bottom: 6px;
}}
table {{
    width: 100%;
    border-collapse: collapse;
    margin: 12px 0;
    font-size: 11px;
}}
th {{
    background-color: #0d1b3e;
    color: #ffffff;
    padding: 8px 10px;
    text-align: left;
    font-weight: 500;
    letter-spacing: 0.3px;
}}
td {{
    padding: 7px 10px;
    border-bottom: 1px solid #dde3f0;
    color: #1a2035;
}}
tr:nth-child(even) td {{
    background-color: #f2f4fa;
}}
tr:last-child td {{
    border-bottom: 2px solid #0d1b3e;
}}
ul, ol {{
    padding-left: 16px;
    margin: 6px 0;
}}
li {{
    margin: 3px 0;
    color: #1a2035;
}}
strong {{
    font-weight: 500;
    color: #0d1b3e;
}}
p {{
    margin: 6px 0;
}}
hr {{
    border: none;
    border-top: 1px solid #dde3f0;
    margin: 16px 0;
}}
em {{
    color: #5a6a8a;
    font-style: normal;
    font-size: 11px;
}}
.footer {{
    margin-top: 30px;
    padding-top: 10px;
    border-top: 1px solid #dde3f0;
    font-size: 10px;
    color: #8a9ab5;
    text-align: right;
    letter-spacing: 0.3px;
}}
</style>
</head>
<body>
{html_content}
<div class="footer">Presale Agent · {today}</div>
</body>
</html>"""

    tmp_dir = tempfile.gettempdir()
    pdf_path = os.path.join(tmp_dir, f"proposal_{session_id[:8]}.pdf")
    HTML(string=full_html).write_pdf(
        pdf_path,
        stylesheets=[CSS(string="@page { margin: 1.2cm 1.4cm; }")]
    )
    return pdf_path


def generate_txt(proposal_md: str, session_id: str) -> str:
    tmp_dir = tempfile.gettempdir()
    txt_path = os.path.join(tmp_dir, f"proposal_{session_id[:8]}.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(proposal_md)
    return txt_path