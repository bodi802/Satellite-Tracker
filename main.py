
from user_input import get_user_inputs
from nasa_fetch import fetch_satellite_data
from analysis import analyze_satellites
from visualization import visualize_satellites

from config import SATELLITES


def main():

    # Get the user's location, timezone, and observation period
    user_data = get_user_inputs()

    # Retrieve satellite position data from NASA SSCWeb
    satellite_tables = fetch_satellite_data(user_data)

    # Check whether any satellites pass over the user's location
    analyze_satellites(satellite_tables, user_data)

    # Display a 3D plot of the satellite trajectories
    if satellite_tables:

        visualize_satellites(satellite_tables, user_data)

    else:

        print("\nNo satellite data available to visualize.")

    # Print a summary of the satellite tracking results
    print("\n" + "=" * 45)
    print("MCEN 1030 - NASA SATELLITE TRACKER")
    print("=" * 45)

    print("Data Source: NASA SSCWeb")

    print("Observation Location:", user_data["city"])

    print("Time Zone:", user_data["timezone"])

    print("Requested Satellites:", list(SATELLITES.keys()))

    print(
        "Successfully Retrieved:",
        list(satellite_tables.keys())
    )

    print(
        "Data Period:",
        user_data["start_time"],
        "to",
        user_data["end_time"]
    )


# Run the main program when this file is executed
if __name__ == "__main__":
    main()

