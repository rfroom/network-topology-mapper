# Network Topology Mapper

A web application that discovers and visualizes network topology by querying Cisco routers and switches using CDP (Cisco Discovery Protocol) and LLDP (Link Layer Discovery Protocol).

## Features

- **Automatic Discovery**: Start from a seed device and recursively discover the entire network
- **CDP/LLDP Support**: Works with both Cisco Discovery Protocol and Link Layer Discovery Protocol
- **Interactive Visualization**: D3.js force-directed graph with drag, zoom, and selection
- **Real-time Updates**: WebSocket connection for live discovery progress
- **Device Details**: View device information, neighbors, and interfaces

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    React Frontend                            │
│  ┌─────────┐  ┌──────────────────┐  ┌─────────────────┐     │
│  │ Sidebar │  │  TopologyGraph   │  │  Device Panel   │     │
│  │  Form   │  │    (D3.js)       │  │    Details      │     │
│  └─────────┘  └──────────────────┘  └─────────────────┘     │
└─────────────────────────────────────────────────────────────┘
                           │
                    REST + WebSocket
                           │
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI Backend                            │
│  ┌─────────────────┐  ┌─────────────────────────────────┐   │
│  │  API Endpoints  │  │     Discovery Engine            │   │
│  │  /api/discover  │  │  ┌───────────┐ ┌────────────┐   │   │
│  │  /api/topology  │  │  │  Netmiko  │ │ CDP/LLDP   │   │   │
│  │  /ws/discovery  │  │  │   SSH     │ │  Parser    │   │   │
│  └─────────────────┘  │  └───────────┘ └────────────┘   │   │
└─────────────────────────────────────────────────────────────┘
                           │
                     SSH Connections
                           │
┌─────────────────────────────────────────────────────────────┐
│              Cisco Network Devices                           │
│         (IOS, IOS-XE, NX-OS Routers/Switches)               │
└─────────────────────────────────────────────────────────────┘
```

## Quick Start

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

The API server starts at `http://localhost:8000`

### Frontend

```bash
cd frontend
npm install
npm start
```

The React app starts at `http://localhost:3000`

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/discover` | Start topology discovery |
| GET | `/api/topology` | Get discovered topology (D3.js format) |
| GET | `/api/devices` | List all discovered devices |
| GET | `/api/devices/{hostname}` | Get specific device details |
| GET | `/api/status` | Get discovery status |
| WS | `/ws/discovery` | WebSocket for real-time updates |

## Usage

1. Enter the seed device IP address (a router/switch to start discovery from)
2. Provide SSH credentials (username/password)
3. Select device type (cisco_ios or cisco_nxos)
4. Click "Start Discovery"
5. Watch the topology build in real-time
6. Click on nodes to view device details

## Requirements

### Backend
- Python 3.8+
- Network access to Cisco devices via SSH
- CDP or LLDP enabled on network devices

### Frontend
- Node.js 16+
- Modern web browser

## Supported Devices

- Cisco IOS routers and switches
- Cisco IOS-XE devices
- Cisco NX-OS switches (Nexus)

## License

MIT
