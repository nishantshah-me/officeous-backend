from io import BytesIO

import pandas as pd
from fastapi.responses import HTMLResponse
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle


def generate_pdf(data):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    table = Table(data)
    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
        ("GRID", (0, 0), (-1, -1), 1, colors.black),
    ])

    # Add conditional styling for status
    for i, row in enumerate(data[1:], start=1):  # Skip header row
        if row[4] == "in progress":
            style.add("BACKGROUND", (4, i), (4, i), colors.yellow)
        elif row[4] in ["done", "completed"]:
            style.add("BACKGROUND", (4, i), (4, i), colors.green)
        elif row[4] == "created":
            style.add("BACKGROUND", (4, i), (4, i), colors.lightgrey)

    table.setStyle(style)
    doc.build([table])
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=timelogs.pdf"}
    )


def generate_xls(data):
    df = pd.DataFrame(data[1:], columns=data[0])  # Skip headers for data rows
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Timelogs")
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=timelogs.xlsx"}
    )


def generate_html(data):
    """Generates an HTML table from the provided data."""
    html_content = """
    <html>
        <head>
            <!-- Google tag (gtag.js) -->
            <script async src="https://www.googletagmanager.com/gtag/js?id=G-2MPWMECWKY"></script>
            <script>
                window.dataLayer = window.dataLayer || [];
                function gtag(){dataLayer.push(arguments);}
                gtag('js', new Date());

                gtag('config', 'G-2MPWMECWKY');
            </script>
            <style>
                table { border-collapse: collapse; width: 100%; }
                th, td { padding: 8px; text-align: left; border: 1px solid #ddd; }
                th { background-color: #f2f2f2; }
                tr:nth-child(even) { background-color: #f9f9f9; }
            </style>
        </head>
        <body>
            <h2>Employee Daily Time Log</h2>
            <table>
                <thead>
                    <tr>
                        <th>Date</th>
                        <th>Employee Name</th>
                        <th>Task Title</th>
                        <th>Spent Hours</th>
                        <th>Status</th>
                        <th>Info</th>
                    </tr>
                </thead>
                <tbody>
    """
    for row in data[1:]:
        html_content += f"""
        <tr>
            <td>{row[0]}</td>
            <td>{row[1]}</td>
            <td>{row[2]}</td>
            <td>{row[3]}</td>
            <td>{row[4]}</td>
            <td>{row[5]}</td>
        </tr>
        """
    html_content += """
                </tbody>
            </table>
        </body>
    </html>
    """
    return HTMLResponse(content=html_content, media_type="text/html")
