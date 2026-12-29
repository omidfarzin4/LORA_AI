import sys
from datetime import datetime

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




if __name__ == "__main__":
    print("Starting MCP server..", file=sys.stderr)
    mcp.run()
