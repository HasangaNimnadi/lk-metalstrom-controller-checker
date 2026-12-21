import json
from google import genai


def analyze_controller_telemetry(api_key: str, telemetry: dict, aircraft_name: str, aircraft_info: dict) -> str:
    """Uses Gemini to analyze controller measurements and recommend Metalstorm settings."""
    client = genai.Client(vertexai=True, api_key=api_key)

    prompt = f"""
You are an elite PC flight-sim hardware engineer and competitive Metalstorm coach.
Analyze the following live game controller test report for a Metalstorm player.

Selected Aircraft: {aircraft_name}
Aircraft Specs: {json.dumps(aircraft_info, indent=2)}

Controller Telemetry JSON:
{json.dumps(telemetry, indent=2)}

Provide a clear, energetic, structured coaching report with:
1. **Controller Hardware Health Verdict** (evaluate center drift, circularity error %, polling rate Hz, trigger health, and M-key/button chatter).
2. **Exact Metalstorm Settings for {aircraft_name}** (recommended Left/Right Deadzone %, Sensitivity multiplier, Action Curve type, and Aim Assist recommendation).
3. **Aiming & Flight Accuracy Diagnosis** (analyze their Reaction Time ms, Aim Trainer accuracy %, and Flight Ring accuracy %).
4. **3 Custom Practice Drills** tailored to their weakest metric so they dominate PC lobbies.
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    return response.text
