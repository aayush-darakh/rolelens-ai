# Record the RoleLens AI demo

Use the [five-minute script](DEMO_SCRIPT.md) as the run of show. This guide prepares the recording environment and a separate fictional profile. The portfolio includes existing screenshots for reference.

## Prepare off-camera

- [ ] Start from the [local demo setup](LOCAL_DEMO.md). With a populated database, run `docker compose up -d` and `docker compose ps` from the project root. Verify all three services are healthy. Open `http://localhost:3000` and check **Connected** and **Healthy**.
- [ ] Start early. The cached restart took about 119.7 seconds in one measured QA run. A fresh model cache needs network access and can take longer. Wait for backend health and do a trial recommendation search before starting the recording. If readiness stalls, inspect `docker compose logs --tail=100 backend` off-camera. [Startup measurement](RELEASE_READINESS.md#backend-performance)
- [ ] Set a browser window or capture region near **1440 × 1080** at **100%** browser zoom. For a 16:9 recording, use **1920 × 1080** at 100% and verify body text in a short playback test. Capture one browser window or tab and keep the table and explanation text readable.
- [ ] Use a clean browser window without personal bookmarks, unrelated tabs, account avatars, downloads, notifications, or password-manager overlays. Share the browser only. Keep terminals, `.env` files, editor windows, Docker details, provider settings, and API request tools outside the capture.
- [ ] Prepare the isolated recording frontend below. Keep `http://localhost:3001` and the normal dashboard on distinct tabs with the normal tab outside the recording window. Confirm the recording tab before editing.

## Use a disposable profile

Run in PowerShell from the project root, with the standard Compose services healthy and port `3001` free. Keep this PowerShell session open so the profile and marker remain available for cleanup. The second frontend selects the disposable identity for profile edits and recommendations while calling the existing FastAPI service.

```powershell
$recordingContainer = 'rolelens-recording-frontend'
if (docker ps -a --filter "name=^/$recordingContainer$" --format '{{.Names}}') { throw 'Finish or clean up the existing recording session first.' }
$recordingMarker = [guid]::NewGuid().ToString('N')
$recordingRequest = @{
  preferred_roles = @('AI Engineer','Python Backend Engineer')
  candidate_skills = @('Python','FastAPI','PostgreSQL','LangGraph','RAG')
  constraints = @{
    recording_fixture = $recordingMarker
    hard_constraints = @{ employment_types = @('internship') }
  }
}
$recordingProfile = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/profiles' `
  -ContentType 'application/json' -Body ($recordingRequest | ConvertTo-Json -Depth 5)
$regularProfile = docker compose exec -T frontend node -p 'process.env.ROLELENS_DEMO_PROFILE_ID'
if ($LASTEXITCODE -ne 0 -or $recordingProfile.id -eq $regularProfile) { throw 'Use only a separate recording profile.' }
docker compose run --rm --no-deps -d --name $recordingContainer -p '127.0.0.1:3001:3000' `
  -e "ROLELENS_DEMO_PROFILE_ID=$($recordingProfile.id)" frontend | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Recording frontend did not start. Use the cleanup below before retrying.' }
$selectedProfile = docker exec $recordingContainer node -p 'process.env.ROLELENS_DEMO_PROFILE_ID'
if ($LASTEXITCODE -ne 0 -or $selectedProfile -ne $recordingProfile.id) { throw 'Stop and clean up before editing.' }
```

Open `http://localhost:3001`. Check Overview health and open Candidate Profile. A fresh disposable profile shows no preference changes, has **Internship** as its mandatory employment type, and allows any location. The segment's test location is intentionally absent from the catalog. Remove that location before the Guided Mode segment. If the recording setup is unavailable, use the normal demo read-only and cancel any editor interaction.

## Capture order

| Time | Page | What must be legible |
| --- | --- | --- |
| 0:00 | Overview | Title, system status, and main navigation |
| 0:55 | Job Recommendations | Query, synthetic disclosure, one result, and ranking evidence |
| 1:50 | Candidate Profile and Recommendations | Save confirmation, previous and new location, empty search, and restoration |
| 3:15 | Career Assistant | Guided Mode notice, saved profile, search result, and explanation |
| 3:55 | Evaluation / Insights | Retrieval comparison, timing context, coverage gaps, and provisional labels |
| 4:40 | Insights | Final takeaway about strict filtering, explainability, evidence, and remaining public deployment work |

- [ ] Speak after data appears, move the pointer deliberately, and pause on saves, totals, and metric values. Keep the browser audio and narration clear.
- [ ] If a request fails, recover off-camera and repeat the segment. For a still-image fallback, label an [existing app capture](../README.md#screenshots) as previously captured.
- [ ] Play the take at its intended viewing size. Check text readability, confirm that only demo information is visible, and verify the descriptions of Guided Mode and benchmark scope. End on the technical conclusion. Keep the recording local until sharing is separately approved.

## Clean up after recording

Run in the same PowerShell session, including after an interrupted take. The transaction checks the marker on the selected profile before touching any rows. It removes only that profile and its preference events. The standard frontend and the regular demo remain available on port `3000`.

```powershell
if (docker ps --filter "name=^/$recordingContainer$" --format '{{.Names}}') { docker stop $recordingContainer | Out-Null }
@'
from uuid import UUID
import sys
from sqlalchemy import delete
from sqlalchemy.orm import Session
from app.db.session import get_engine
from app.models import PreferenceEvent, UserProfile

profile_id, marker = UUID(sys.argv[1]), sys.argv[2]
with Session(get_engine()) as session, session.begin():
    profile = session.get(UserProfile, profile_id, with_for_update=True)
    if profile is None or profile.constraints.get("recording_fixture") != marker:
        raise SystemExit("Recording profile marker did not match.")
    session.execute(delete(PreferenceEvent).where(PreferenceEvent.user_profile_id == profile_id))
    session.delete(profile)
print("Disposable profile and its preference history removed.")
'@ | docker compose exec -T backend python - $recordingProfile.id $recordingMarker
if ($LASTEXITCODE -ne 0) { throw 'Keep the session and verify the recording profile before retrying cleanup.' }
```
