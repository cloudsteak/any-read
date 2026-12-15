# Settings OpenTofu loads automatically (no flags, no GitHub variables).
# Change a value, merge to main, and the infrastructure workflow applies it.

# Google OAuth web client id. It is public, not a secret. Create the client once in the Google Cloud
# console (docs/mvp.md, "Google OAuth") and paste its id here. Empty means sign-in is switched off.
google_client_id = "48130507642-lo70t4spqk2agaava429tb9irft8fcmj.apps.googleusercontent.com"

# Speech model: "chirp3hd" (Cloud Text-to-Speech) or "gemini" (Vertex AI).
tts_provider = "chirp3hd"
