import time
import httpx
from ultralytics import YOLO

from sentinel.comms.payload import ThreatCode

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------
# The IP address of your Gateway server (if running locally, use localhost)
GATEWAY_URL = "http://localhost:8000/api/simulate"

# Your Sentinel Node ID (e.g., Node 6 for a new Camera Node)
NODE_ID = 6

# Load the YOLOv8 model (ultralytics downloads yolov8n.pt on first run if missing)
# Replace with a path to custom-trained weights (e.g., best.pt) if available.
try:
    model = YOLO("yolov8n.pt")
    print("Model loaded successfully!")
except Exception as e:
    print(f"Warning: Could not load model. Error: {e}")
    model = None

# ---------------------------------------------------------
# Threat Mapping (matches sentinel/comms/payload.py ThreatCode)
# ---------------------------------------------------------
# Map YOLOv8 class names to Eco-Mesh binary protocol ThreatCode values
CLASS_MAP = {
    "person": ThreatCode.POACHER,  # Map YOLO's 'person' to POACHER alert
    "car": ThreatCode.VEHICLE,     # Map 'car' to VEHICLE alert
    "truck": ThreatCode.VEHICLE,   # Map 'truck' to VEHICLE alert
}


def build_lora_payload(threat_code: ThreatCode, confidence_pct: int) -> dict:
    """
    Build a decoded Eco-Mesh alert payload matching gateway /api/simulate schema.
    """
    now = int(time.time())
    if confidence_pct >= 80:
        severity = "critical"
    elif confidence_pct >= 60:
        severity = "warning"
    else:
        severity = "info"

    return {
        "msg_type": "alert",
        "threat": {
            "class": threat_code.name,
            "code": int(threat_code),
            "confidence": confidence_pct,
            "severity": severity,
        },
        "location": {
            "latitude": -1.5000,   # Mock camera GPS
            "longitude": 35.2000,
            "gps_valid": True,
        },
        "timestamp": now,
        "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "node": {
            "id": NODE_ID,
            "name": f"Camera Node #{NODE_ID}",
            "battery_pct": 95,
            "cpu_temp_c": 45,
            "audio_db": 0,         # Cameras don't report audio dB
        },
        "flags": {
            "gps_valid": True,
            "solar_charging": True,
            "buffer_overflow": False,
        },
    }

def process_image(image_path):
    """Run inference on an image and send alerts if found."""
    if not model:
        print("Model not loaded. Cannot process image.")
        return

    print(f"Analyzing {image_path}...")
    
    # Run YOLOv8 inference
    results = model(image_path)
    
    found_threat = False

    for result in results:
        boxes = result.boxes
        for box in boxes:
            # Get confidence (0.0 to 1.0)
            conf = float(box.conf[0])
            conf_pct = int(conf * 100)
            
            # Get class name
            cls_id = int(box.cls[0])
            class_name = model.names[cls_id].lower()

            if conf_pct >= 60 and class_name in CLASS_MAP:
                found_threat = True
                threat_code = CLASS_MAP[class_name]
                print(f"⚠️ DETECTED: {class_name.upper()} (Confidence: {conf_pct}%)")
                
                # Send the alert to the gateway
                payload = build_lora_payload(threat_code, conf_pct)
                try:
                    response = httpx.post(GATEWAY_URL, json=payload, timeout=5)
                    if response.status_code == 200:
                        print("✅ Alert transmitted to Gateway successfully!")
                    else:
                        print(f"❌ Gateway returned HTTP {response.status_code}")
                except Exception as e:
                    print(f"❌ Failed to reach Gateway: {e}")

    if not found_threat:
        print("✅ Frame clear. No threats detected.")

# ---------------------------------------------------------
# Main Execution (Example Usage)
# ---------------------------------------------------------
if __name__ == "__main__":
    print("--- Sentinel Edge Camera Node Started ---")
    
    # We will test the node directly on the trail-camera image we generated earlier
    image_to_test = "dashboard/assets/images/poacher.png"
    
    # Let's wait a few seconds to let the server process finish starting if it just booted
    time.sleep(2)
    process_image(image_to_test)
