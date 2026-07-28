import os
import time
import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

# --- CONFIGURATION ---
# Store sensitive keys in Environment Variables on your web host!
ROBLOX_API_KEY = os.getenv("ROBLOX_API_KEY", "YOUR_OPEN_CLOUD_API_KEY")
USER_ID = os.getenv("ROBLOX_USER_ID", "YOUR_ROBLOX_USER_ID")
UNIVERSE_ID = os.getenv("ROBLOX_UNIVERSE_ID", "YOUR_GAME_UNIVERSE_ID")


def upload_asset_to_roblox(image_url):
    """Downloads an image from a URL and uploads it as a Decal via Roblox Open Cloud."""
    try:
        # Download image from URL
        img_res = requests.get(image_url, timeout=10)
        if img_res.status_code != 200:
            return None, "Failed to download image from provided URL."

        # Prepare metadata and file payload
        upload_url = "https://apis.roblox.com/assets/v1/assets"
        headers = {"x-api-key": ROBLOX_API_KEY}

        metadata = {
            "assetType": "Decal",
            "displayName": "Dynamic External Texture",
            "creationContext": {"creator": {"userId": str(USER_ID)}},
        }

        files = {
            "request": (
                None,
                requests.compat.json.dumps(metadata),
                "application/json",
            ),
            "fileContent": ("image.png", img_res.content, "image/png"),
        }

        # Send POST request to create asset
        post_res = requests.post(upload_url, headers=headers, files=files)
        op_data = post_res.json()

        operation_path = op_data.get("path")
        if not operation_path:
            return None, f"Roblox API Error: {op_data}"

        # Poll operation until creation completes
        status_url = f"https://apis.roblox.com/assets/v1/{operation_path}"

        for _ in range(15):  # Timeout after ~30 seconds
            poll_res = requests.get(status_url, headers=headers).json()
            if poll_res.get("done"):
                asset_id = poll_res.get("response", {}).get("assetId")
                return asset_id, None
            time.sleep(2)

        return None, "Asset creation timed out on Roblox."
    except Exception as e:
        return None, str(e)


def grant_universe_permission(asset_id):
    """Grants 'Use' permission for the newly created asset to your game's Universe ID."""
    permission_url = (
        "https://apis.roblox.com/asset-permissions-api/v1/assets/permissions"
    )
    headers = {
        "x-api-key": ROBLOX_API_KEY,
        "Content-Type": "application/json",
    }

    payload = {
        "requests": [
            {
                "subjectType": "Universe",
                "subjectId": str(UNIVERSE_ID),
                "action": "Use",
                "assetIds": [str(asset_id)],
            }
        ]
    }

    res = requests.patch(permission_url, headers=headers, json=payload)
    return res.status_code == 200


@app.route("/process-image", methods=["POST"])
def process_image():
    data = request.get_json()
    image_url = data.get("imageUrl") if data else None

    if not image_url:
        return jsonify({"success": False, "error": "Missing imageUrl"}), 400

    # 1. Upload to Roblox
    asset_id, error = upload_asset_to_roblox(image_url)
    if error or not asset_id:
        return jsonify({"success": False, "error": error}), 500

    # 2. Grant permissions to game Universe
    perm_success = grant_universe_permission(asset_id)
    if not perm_success:
        print(f"Warning: Failed to auto-share asset {asset_id} with game.")

    return jsonify({"success": True, "assetId": asset_id})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)