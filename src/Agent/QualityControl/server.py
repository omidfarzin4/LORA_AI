import sys

from typing import Literal

from fastmcp import FastMCP

mcp = FastMCP("Morphotonics Server")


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
    from Agent.QualityControl.quality_control import analyze

    return analyze(image_path, analysis, grid_rows, grid_cols)



if __name__ == "__main__":
    print("Starting MCP server..", file=sys.stderr)
    mcp.run()
