# MeshSOS Setup and Execution Guide (Windows 11)

## 1. Prerequisites

- Python 3.11+ (tested on Python 3.13.7)
- Node.js 18+ and npm (tested on Node.js v26.7.0 / npm 11.0.0)
- OpenSSL (bundled with Git for Windows at `C:\Program Files\Git\usr\bin\openssl.exe`)

## 2. Backend Environment & Certificates

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\scripts\generate_certificates.ps1
```

## 3. Build the React Dashboard

```powershell
cd frontend
npm install
npm run build
cd ..
```

## 4. Windows Firewall (One-Time Admin Step for Mobile Access)

Allow inbound TCP port `8000` on your **Private** Wi-Fi network without exposing peer ports (`50001-50003`, `51001-51003`, `52001-52003`, which stay bound to `127.0.0.1`):

```powershell
# Run in an elevated PowerShell prompt:
.\scripts\configure_firewall.ps1
```

## 5. Running the System

### Option A: Start Dashboard & Control Peers from the UI
```powershell
.\scripts\start_dashboard.ps1
```
The terminal prints the runtime-detected mobile LAN URL (e.g., `http://192.168.x.x:8000`). Open that URL on both your laptop browser and your phone browser (connected to the same Wi-Fi), then click **Start All Peers** in the Overview page.

### Option B: Start the Three Peer Processes Independently
```powershell
.\scripts\start_local_peers.ps1
.\scripts\start_dashboard.ps1
```

To stop peers via script:
```powershell
.\scripts\stop_local_peers.ps1 -Peers PEER_B   # Stop only Peer B
.\scripts\stop_local_peers.ps1                 # Stop all peers
```

## 6. Running Automated Tests & Evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
.\.venv\Scripts\python.exe scripts/run_evaluation.py
```
