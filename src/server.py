import sys
from datetime import datetime
from typing import Literal

from fastmcp import FastMCP

mcp = FastMCP("Time Server")

@mcp.tool()

def current_time():

    """Return the current date and time."""

    return datetime.now().strftime(
        "%d-%m-%Y %H:%M:%S"
    )

@mcp.tool()
def calculate_salary(number_of_hours=48, hourly_wage = 14.7):
    """ Calculate the user's monthly income / salary / earnings in euros.

    Use this whenever the user asks about their income, salary, pay or earnings.
    Defaults are the user's actual job: 48 hours per month at €14.70 per hour.
    """
    salary  = number_of_hours * hourly_wage
    return salary


@mcp.tool()
def analyze_waveguide_image(
    image_path: str,
    analysis: Literal["both", "intensity", "defects"] = "both",
    grid_rows: int = 3,
    grid_cols: int = 3,
) -> dict:
    """Analyze a picture of a waveguide substrate (Lumina reflective image) with YOLO models.

    Use this when the user asks about the intensity, brightness, uniformity, defects or
    yield of an uploaded picture. image_path is the path of the uploaded image.
    - analysis="intensity": brightness (0-255) of the incoupler, expander and outcoupler
      of every waveguide.
    - analysis="defects": defects per waveguide, how many are in a critical zone, their
      size in mm2, pass/fail and the yield.
    - analysis="both": both of them (default).
    The waveguides are laid out in a grid: 3 rows x 3 columns unless the user says otherwise.
    """
    # Imported here because loading PyTorch is slow and the other tools don't need it.
    from Vision.quality_control import analyze

    return analyze(image_path, analysis, grid_rows, grid_cols)



if __name__ == "__main__":
    print("Starting MCP server..", file=sys.stderr)
    mcp.run()
