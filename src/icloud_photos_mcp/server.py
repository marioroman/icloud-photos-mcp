"""MCP server to query iCloud Photos library for cities and dates."""

import time
from collections import Counter

from mcp.server.fastmcp import FastMCP

import objc  # noqa: F401
from Photos import PHAsset, PHFetchOptions, PHPhotoLibrary
from CoreLocation import CLLocation, CLGeocoder
from Foundation import NSRunLoop, NSDate, NSPredicate

mcp = FastMCP("icloud-photos")


def _ensure_photo_access():
    """Request Photos library access and return authorization status."""
    status = PHPhotoLibrary.authorizationStatusForAccessLevel_(0)  # 0 = readWrite
    if status == 0:  # notDetermined
        result = [None]
        done = [False]

        def handler(new_status):
            result[0] = new_status
            done[0] = True

        PHPhotoLibrary.requestAuthorizationForAccessLevel_handler_(0, handler)
        while not done[0]:
            NSRunLoop.currentRunLoop().runUntilDate_(
                NSDate.dateWithTimeIntervalSinceNow_(0.1)
            )
        return result[0]
    return status


@mcp.tool()
def photo_library_status() -> dict:
    """Check Photos library authorization status.

    Returns:
        Dictionary with status code and description.
    """
    status = _ensure_photo_access()
    status_map = {0: "notDetermined", 1: "restricted", 2: "denied", 3: "authorized", 4: "limited"}
    # Also check how many assets are available
    options = PHFetchOptions.alloc().init()
    assets = PHAsset.fetchAssetsWithMediaType_options_(1, options)
    return {
        "status_code": status,
        "status": status_map.get(status, "unknown"),
        "total_image_assets": assets.count(),
    }


def _reverse_geocode(lat: float, lon: float) -> str | None:
    """Reverse geocode coordinates to city name."""
    geocoder = CLGeocoder.alloc().init()
    location = CLLocation.alloc().initWithLatitude_longitude_(lat, lon)
    result = [None]
    done = [False]

    def handler(placemarks, error):
        if placemarks and len(placemarks) > 0:
            pm = placemarks[0]
            result[0] = pm.locality() or pm.administrativeArea()
        done[0] = True

    geocoder.reverseGeocodeLocation_completionHandler_(location, handler)
    while not done[0]:
        NSRunLoop.currentRunLoop().runUntilDate_(
            NSDate.dateWithTimeIntervalSinceNow_(0.1)
        )
    return result[0]


def _fetch_assets(start_date: str | None, end_date: str | None, limit: int):
    """Fetch photo assets from the Photos library."""
    _ensure_photo_access()
    options = PHFetchOptions.alloc().init()
    predicates = []

    if start_date:
        predicates.append(f"creationDate >= CAST('{start_date}T00:00:00Z', 'NSDate')")
    if end_date:
        predicates.append(f"creationDate <= CAST('{end_date}T23:59:59Z', 'NSDate')")

    if predicates:
        options.setPredicate_(NSPredicate.predicateWithFormat_(" AND ".join(predicates)))

    assets = PHAsset.fetchAssetsWithMediaType_options_(1, options)  # 1 = Image
    return assets, min(assets.count(), limit)


@mcp.tool()
def list_photo_locations(
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 500,
) -> list[dict]:
    """List cities and dates where photos were taken.

    Args:
        start_date: Filter from this date (YYYY-MM-DD)
        end_date: Filter until this date (YYYY-MM-DD)
        limit: Max photos to scan (geocoding is rate-limited)

    Returns:
        List of {city, date, photos} sorted by date descending.
    """
    assets, count = _fetch_assets(start_date, end_date, limit)

    seen: dict[tuple, str] = {}
    results = []

    for i in range(count):
        asset = assets.objectAtIndex_(i)
        loc = asset.location()
        date = asset.creationDate()

        if not loc or not date:
            continue

        lat = loc.coordinate().latitude
        lon = loc.coordinate().longitude
        date_str = str(date.descriptionWithLocale_(None))[:10]

        # Deduplicate by ~1km grid cell per day
        key = (round(lat, 2), round(lon, 2), date_str)
        if key in seen:
            results.append({"city": seen[key], "date": date_str})
            continue

        city = _reverse_geocode(lat, lon)
        if city:
            seen[key] = city
            results.append({"city": city, "date": date_str})

        time.sleep(0.1)  # Rate limit geocoding

    counts = Counter((r["city"], r["date"]) for r in results)
    return sorted(
        [{"city": c, "date": d, "photos": n} for (c, d), n in counts.items()],
        key=lambda x: x["date"],
        reverse=True,
    )


@mcp.tool()
def list_cities(
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 1000,
) -> list[dict]:
    """List unique cities where photos were taken, with photo count.

    Args:
        start_date: Filter from this date (YYYY-MM-DD)
        end_date: Filter until this date (YYYY-MM-DD)
        limit: Max photos to scan
    """
    assets, count = _fetch_assets(start_date, end_date, limit)

    seen: dict[tuple, str] = {}
    cities: Counter = Counter()

    for i in range(count):
        asset = assets.objectAtIndex_(i)
        loc = asset.location()
        if not loc:
            continue

        lat = loc.coordinate().latitude
        lon = loc.coordinate().longitude
        key = (round(lat, 2), round(lon, 2))

        if key in seen:
            cities[seen[key]] += 1
            continue

        city = _reverse_geocode(lat, lon)
        if city:
            seen[key] = city
            cities[city] += 1

        time.sleep(0.1)

    return sorted(
        [{"city": c, "photos": n} for c, n in cities.items()],
        key=lambda x: x["photos"],
        reverse=True,
    )


def main():
    mcp.run()


if __name__ == "__main__":
    main()
