# Producing a reviewable cut

Upload a video up to 2 GiB on Workspace. Batch images, videos, Markdown or logs belong in Media library. Handle one game per workspace. A repeated upload reuses its earlier result. To regenerate, use the source detail page. Keep the original unchanged.

With local templates, FFmpeg samples scene boundaries, motion and audio. At 45 seconds and above, the defaults select up to three non-overlapping ten-second windows in time order. With Ollama enabled, visual copy is based on sampled frames after selection. Inspect the actual output including the first and last seconds. SRT files contain promotional copy, not speech transcripts. Check small HUD details, sound levels, control prompts, subtitles and silent clips. For a chase, keep the lead-in and the resolution. For building games, preserve before and after. For a puzzle avoid revealing the solution unless requested.

For agent editing use local HTTP only. From the independent workspace read APP_BASE_URL and API_KEY in memory, never echo them. Restrict the target to the loopback instance matching STUDIO_ID from /healthz. Use X-API-Key, no redirects, and a multipart client. The original goes under data/assets. POST /api/assets/scan then GET /api/assets. Identify asset_id by filename and content before processing. POST /api/assets/{asset_id}/process or prepare your own MP4 cuts and POST /api/operations/editorial with fields horizontal (16:9 MP4), vertical (9:16 MP4) and manifest (JSON string). Example manifest shape

```json
{"asset_id":1,"title":"Crossing the bay","hook":"One ferry left.","body":"Explore the bay on Steam.","summary_zh":"渡船离开海湾。","notes_zh":"复核开场和字幕。","hashtags":["#IndieGame"],"platforms":{"x":{"text":"One ferry left. #IndieGame"},"youtube_shorts":{"title":"The last crossing","description":"Explore the bay on Steam."},"tiktok":{"caption":"Would you make the crossing? #IndieGame"}}}
```

Customize every field. A replacement can specify replaces_pack_id for an unpublished version. Retrieve GET /api/packs/{id} to review all three distinct tracking URLs. Verify actual link placements, especially custom YouTube and TikTok copy. Use review_url for a signed-in user. Local export requires confirmation. Default destinations are data/outputs/videos, data/outputs/content, data/outputs/assets and data/outputs/drafts. No action here grants publication permission.
