import urllib.request
from database.db import list_jobs

def verify():
    jobs = list_jobs(limit=5)
    print("Found recent jobs:", len(jobs))
    base = "http://localhost:5000"

    # Static routes
    for r in ["/", "/dubbing", "/history"]:
        res = urllib.request.urlopen(f"{base}{r}")
        print(f"Route {r:15s} -> Status: {res.status}")

    # Job specific routes
    for j in jobs:
        jid = j["id"]
        status = j["status"]
        print(f"\nChecking Job #{jid} (status: {status}):")
        for sub in [f"/processing/{jid}", f"/transcript/{jid}"]:
            try:
                res = urllib.request.urlopen(f"{base}{sub}")
                print(f"  {sub:25s} -> Status: {res.status}")
            except Exception as e:
                print(f"  {sub:25s} -> Error: {e}")

        if status == "completed":
            for sub in [f"/result/{jid}", f"/api/dubbing/download/{jid}", f"/api/dubbing/subtitles/{jid}"]:
                try:
                    res = urllib.request.urlopen(f"{base}{sub}")
                    print(f"  {sub:25s} -> Status: {res.status} (Content-Type: {res.headers.get('Content-Type')})")
                except Exception as e:
                    print(f"  {sub:25s} -> Error: {e}")

if __name__ == "__main__":
    verify()
