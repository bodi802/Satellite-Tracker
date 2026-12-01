
import requests
import pandas as pd

from config import (
    URL,
    BASE_URL,
    SATELLITES,
    COORDINATE_SYSTEMS,
    RESOLUTION_FACTOR,
    CHUNK_DAYS,
    REQUEST_TIMEOUT
)


# Unwrap NASA's nested response values
def unwrap(value):

    while (
        isinstance(value, list)
        and len(value) == 2
        and isinstance(value[0], str)
    ):
        value = value[1]

    return value


# Convert response values into consistent lists
def as_list(value):

    value = unwrap(value)

    if value is None:
        return []

    if isinstance(value, list):
        return [unwrap(item) for item in value]

    return [unwrap(value)]


# Search the NASA catalog for satellite entries
def find_satellites(obj):

    obj = unwrap(obj)

    found = []

    if isinstance(obj, dict):

        if "Id" in obj:
            found.append(obj)

        for value in obj.values():
            found.extend(find_satellites(value))

    elif isinstance(obj, list):

        for value in obj:
            found.extend(find_satellites(value))

    return found


# Convert coordinate values into numbers
def numeric_values(value):

    value = unwrap(value)

    if not isinstance(value, list):
        return []

    values = []

    for item in value:

        try:
            values.append(float(unwrap(item)))

        except (ValueError, TypeError):
            values.append(float("nan"))

    return values


# Extract timestamps and coordinates from NASA's response
def parse_nasa_response(response):

    result = unwrap(response.json())

    data_result = unwrap(
        result.get("Result", result)
    )

    status = data_result.get("StatusCode", "SUCCESS")

    if status != "SUCCESS":

        raise ValueError(
            f"NASA response status: {status}"
        )

    satellite_list = as_list(
        data_result.get("Data", [])
    )

    frames = []

    for sat_item in satellite_list:

        sat_data = unwrap(sat_item)

        # Extract satellite timestamps
        raw_times = as_list(
            sat_data.get("Time", [])
        )

        times = pd.to_datetime(
            [unwrap(t) for t in raw_times],
            utc=True,
            errors="coerce"
        )

        # Extract coordinates from GSE and GEO systems
        coordinates = as_list(
            sat_data.get("Coordinates", [])
        )

        coordinate_data = {}

        for coord_item in coordinates:

            coord = unwrap(coord_item)

            system = str(
                unwrap(
                    coord.get("CoordinateSystem", "")
                )
            ).upper()

            if system in ["GSE", "GEO"]:

                coordinate_data[system] = {
                    "X": numeric_values(coord.get("X", [])),
                    "Y": numeric_values(coord.get("Y", [])),
                    "Z": numeric_values(coord.get("Z", []))
                }

        # Skip entries missing either coordinate system
        if "GSE" not in coordinate_data:
            continue

        if "GEO" not in coordinate_data:
            continue

        gse = coordinate_data["GSE"]
        geo = coordinate_data["GEO"]

        # Match the lengths of all coordinate arrays
        lengths = [
            len(times),
            len(gse["X"]),
            len(gse["Y"]),
            len(gse["Z"]),
            len(geo["X"]),
            len(geo["Y"]),
            len(geo["Z"])
        ]

        n = min(lengths)

        if n == 0:
            continue

        # Store timestamps and coordinates in a DataFrame
        df = pd.DataFrame({
            "Time": times[:n],

            "X": gse["X"][:n],
            "Y": gse["Y"][:n],
            "Z": gse["Z"][:n],

            "GEO_X": geo["X"][:n],
            "GEO_Y": geo["Y"][:n],
            "GEO_Z": geo["Z"][:n]
        })

        df = df.dropna().reset_index(drop=True)

        if not df.empty:
            frames.append(df)

    # Combine all parsed satellite data
    if frames:

        return pd.concat(
            frames,
            ignore_index=True
        )

    return pd.DataFrame()


# Retrieve satellite position data from NASA SSCWeb
def fetch_satellite_data(user_data):

    # Convert observation times to UTC
    start = pd.Timestamp(
        user_data["start_time"]
    ).tz_convert("UTC")

    end = pd.Timestamp(
        user_data["end_time"]
    ).tz_convert("UTC")

    satellite_tables = {}

    print("\n================================")
    print("FETCHING NASA SATELLITE DATA")
    print("================================")

    print("Start:", start)
    print("End:", end)

    # Retrieve the list of satellites available through NASA
    try:

        response = requests.get(
            BASE_URL + "/observatories",
            headers={"Accept": "application/json"},
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        catalog = unwrap(response.json())

        catalog_items = find_satellites(catalog)

        catalog_ids = {
            str(item.get("Id", "")).lower()
            for item in catalog_items
        }

        print("\nNASA catalog loaded.")
        print("Catalog entries:", len(catalog_items))

    except Exception as error:

        print("Could not retrieve NASA catalog.")
        print("Error:", error)

        return satellite_tables

    # Request data for each selected satellite
    for satellite_name, sat_id in SATELLITES.items():

        print("\n--------------------------------")
        print("SATELLITE:", satellite_name)
        print("NASA ID:", sat_id)
        print("--------------------------------")

        if sat_id not in catalog_ids:

            print("Satellite not found in NASA catalog.")

            continue

        current = start
        frames = []
        successful_chunks = 0

        # Divide the observation period into smaller requests
        while current <= end:

            chunk_end = min(
                current + pd.Timedelta(days=CHUNK_DAYS),
                end
            )

            start_string = current.strftime(
                "%Y%m%dT%H%M%SZ"
            )

            end_string = chunk_end.strftime(
                "%Y%m%dT%H%M%SZ"
            )

            print(
                "Requesting:",
                start_string,
                "to",
                end_string
            )

            # Build the NASA SSCWeb request URL
            endpoint = (
                f"{URL}/{sat_id}/"
                f"{start_string},{end_string}/"
                f"{COORDINATE_SYSTEMS}/"
            )

            try:

                response = requests.get(
                    endpoint,
                    params={
                        "resolutionFactor": RESOLUTION_FACTOR
                    },
                    headers={"Accept": "application/json"},
                    timeout=REQUEST_TIMEOUT
                )

                response.raise_for_status()

                # Parse the returned satellite coordinates
                df = parse_nasa_response(response)

                if not df.empty:

                    frames.append(df)

                    successful_chunks += 1

                    print(
                        "Received",
                        len(df),
                        "data points."
                    )

                else:

                    print("No usable data in this interval.")

            except Exception as error:

                print("NASA request failed:", error)

            if chunk_end >= end:
                break

            current = chunk_end

        # Combine and organize all retrieved data
        if frames:

            combined = pd.concat(
                frames,
                ignore_index=True
            )

            combined = combined.drop_duplicates(
                subset=["Time"]
            )

            combined = combined.sort_values(
                "Time"
            ).reset_index(drop=True)

            satellite_tables[satellite_name] = combined

            print("\n", satellite_name, "- SUCCESS!")

            print("Successful chunks:", successful_chunks)

            print("Total data points:", len(combined))

            print(
                "Data sampling interval:",
                combined["Time"].diff().median()
            )

        else:

            print(
                satellite_name,
                "- No usable data returned."
            )

    # Display the final data retrieval results
    print("\n================================")
    print("NASA DATA RETRIEVAL COMPLETE")
    print("================================")

    print(
        "Successfully processed:",
        list(satellite_tables.keys())
    )

    return satellite_tables
