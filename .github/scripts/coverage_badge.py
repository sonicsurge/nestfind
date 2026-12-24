"""Print a coverage badge as SVG: coverage_badge.py <coverage.json>"""

import json
import sys

with open(sys.argv[1], encoding="utf-8") as report:
    percent = json.load(report)["totals"]["percent_covered_display"]

color = "#2e7d32" if float(percent) >= 80 else "#b26a00"
print(
    f"""<svg xmlns="http://www.w3.org/2000/svg" width="106" height="20" role="img" \
aria-label="coverage: {percent}%">
  <title>Backend branch coverage: {percent}%</title>
  <clipPath id="r"><rect width="106" height="20" rx="3"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="64" height="20" fill="#444"/>
    <rect x="64" width="42" height="20" fill="{color}"/>
  </g>
  <g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" \
text-anchor="middle">
    <text x="32" y="14">coverage</text>
    <text x="85" y="14">{percent}%</text>
  </g>
</svg>"""
)
