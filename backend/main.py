"""
FastAPI backend for network topology discovery application.
Provides REST and WebSocket endpoints for discovering and querying network topology.
"""

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.background import BackgroundTasks
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Literal
import uuid
import asyncio
import json
from datetime import datetime
from contextlib import asynccontextmanager
from dataclasses import asdict

# Import from discovery module
from discovery import (
    DeviceCredentials,
    NeighborInfo,
    discover_topology_from_seed
)

# --- Models ---

class DiscoveryRequest(BaseModel):
    """Request model for starting a topology discovery"""
    seed_device: str = Field(..., description="IP or hostname of seed device")
    username: str = Field(..., description="Login username for devices")
    password: str = Field(..., description="Login password for devices")
    device_type: str = Field(default="cisco_ios", description="Type of network device")

class InterfaceInfo(BaseModel):
    """Model representing a network interface"""
    name: str
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    is_up: bool = True
    speed: Optional[int] = None

class DeviceResponse(BaseModel):
    """Model representing a network device"""
    hostname: str
    ip: Optional[str] = None
    platform: str = ""
    interfaces: List[InterfaceInfo] = []
    neighbors: List[str] = []

class TopologyNode(BaseModel):
    """Model representing a node in the topology graph (for D3.js)"""
    id: str
    name: str
    ip: Optional[str] = None
    platform: str = ""
    group: int = 1

class TopologyLink(BaseModel):
    """Model representing a link between nodes in the topology graph (for D3.js)"""
    source: str
    target: str
    source_port: str = ""
    target_port: str = ""
    value: int = 1

class TopologyResponse(BaseModel):
    """Model representing the complete topology (for D3.js)"""
    nodes: List[TopologyNode]
    links: List[TopologyLink]

class DiscoveryStatus(BaseModel):
    """Model representing the current discovery status"""
    status: Literal["idle", "running", "complete", "error"] = "idle"
    progress: float = 0.0
    devices_found: int = 0
    message: Optional[str] = None
    error: Optional[str] = None

# --- Application State ---

class AppState:
    """Class to hold application state"""

    def __init__(self):
        self.discovery_id: Optional[str] = None
        self.discovery_status: DiscoveryStatus = DiscoveryStatus()
        self.topology: Dict[str, DeviceResponse] = {}
        self.raw_topology: Dict[str, List[NeighborInfo]] = {}
        self.ws_clients: List[WebSocket] = []
        self.lock = asyncio.Lock()

    async def update_status(self, **kwargs):
        """Update discovery status and notify WebSocket clients"""
        async with self.lock:
            for key, value in kwargs.items():
                setattr(self.discovery_status, key, value)

            for client in list(self.ws_clients):
                try:
                    await client.send_text(self.discovery_status.model_dump_json())
                except Exception:
                    self.ws_clients.remove(client)

    async def reset(self):
        """Reset the application state"""
        async with self.lock:
            self.discovery_id = None
            self.discovery_status = DiscoveryStatus()
            self.topology = {}
            self.raw_topology = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager"""
    app.state.app_state = AppState()
    yield

# --- FastAPI Application ---

app = FastAPI(
    title="Network Topology Discovery API",
    description="API for discovering and querying network topology via CDP/LLDP",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Helper Functions ---

def _convert_to_d3_format(raw_topology: Dict[str, List[NeighborInfo]]) -> TopologyResponse:
    """Convert discovery topology to D3.js format"""
    nodes = []
    links = []
    node_map = {}
    link_set = set()

    # Create nodes for all devices
    for idx, (hostname, neighbors) in enumerate(raw_topology.items()):
        node_map[hostname] = str(idx)

        # Get IP from first neighbor that lists this device
        ip = None
        platform = ""
        for n in neighbors:
            if n.neighbor_ip:
                ip = n.neighbor_ip
            if n.platform:
                platform = n.platform
            break

        nodes.append(TopologyNode(
            id=str(idx),
            name=hostname,
            ip=ip,
            platform=platform,
            group=1
        ))

    # Also add neighbor nodes that weren't discovered directly
    for hostname, neighbors in raw_topology.items():
        for neighbor in neighbors:
            if neighbor.neighbor_hostname and neighbor.neighbor_hostname not in node_map:
                idx = len(nodes)
                node_map[neighbor.neighbor_hostname] = str(idx)
                nodes.append(TopologyNode(
                    id=str(idx),
                    name=neighbor.neighbor_hostname,
                    ip=neighbor.neighbor_ip,
                    platform=neighbor.platform,
                    group=2  # Undiscovered devices
                ))

    # Create links
    for hostname, neighbors in raw_topology.items():
        for neighbor in neighbors:
            if neighbor.neighbor_hostname and neighbor.neighbor_hostname in node_map:
                source_id = node_map[hostname]
                target_id = node_map[neighbor.neighbor_hostname]

                # Avoid duplicate links
                link_key = tuple(sorted([source_id, target_id]))
                if link_key not in link_set:
                    link_set.add(link_key)
                    links.append(TopologyLink(
                        source=source_id,
                        target=target_id,
                        source_port=neighbor.local_interface,
                        target_port=neighbor.remote_interface
                    ))

    return TopologyResponse(nodes=nodes, links=links)

# --- API Endpoints ---

@app.post("/api/discover", status_code=status.HTTP_202_ACCEPTED)
async def start_discovery(
    request: DiscoveryRequest,
    background_tasks: BackgroundTasks
):
    """Start a new topology discovery from a seed device"""
    state = app.state.app_state

    if state.discovery_status.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Discovery already in progress"
        )

    discovery_id = str(uuid.uuid4())
    state.discovery_id = discovery_id

    await state.reset()
    state.discovery_status.status = "running"
    state.discovery_status.message = "Discovery started"

    background_tasks.add_task(
        _run_discovery,
        state,
        request.seed_device,
        request.username,
        request.password,
        request.device_type
    )

    return {
        "discovery_id": discovery_id,
        "message": "Discovery started in background",
        "status_url": "/api/status"
    }

async def _run_discovery(
    state: AppState,
    seed_device: str,
    username: str,
    password: str,
    device_type: str
):
    """Background task to run discovery"""
    credentials = DeviceCredentials(
        hostname=seed_device,
        username=username,
        password=password,
        device_type=device_type
    )

    try:
        await state.update_status(message=f"Connecting to {seed_device}")

        # Run discovery in executor (it's synchronous)
        loop = asyncio.get_event_loop()
        raw_topology = await loop.run_in_executor(
            None,
            discover_topology_from_seed,
            credentials
        )

        state.raw_topology = raw_topology

        # Convert to device responses
        for hostname, neighbors in raw_topology.items():
            neighbor_names = [n.neighbor_hostname for n in neighbors if n.neighbor_hostname]
            ip = neighbors[0].neighbor_ip if neighbors else None
            platform = neighbors[0].platform if neighbors else ""

            device = DeviceResponse(
                hostname=hostname,
                ip=ip,
                platform=platform,
                neighbors=neighbor_names
            )
            state.topology[hostname] = device

        await state.update_status(
            status="complete",
            progress=1.0,
            devices_found=len(raw_topology),
            message=f"Discovery complete. Found {len(raw_topology)} devices."
        )

    except Exception as e:
        await state.update_status(
            status="error",
            error=str(e),
            message="Discovery failed"
        )

@app.get("/api/topology", response_model=TopologyResponse)
async def get_topology():
    """Get discovered topology in D3.js format"""
    state = app.state.app_state

    if not state.raw_topology:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No topology discovered yet. Start discovery first."
        )

    return _convert_to_d3_format(state.raw_topology)

@app.get("/api/devices", response_model=List[DeviceResponse])
async def list_devices():
    """List all discovered devices"""
    state = app.state.app_state

    if not state.topology:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No devices discovered yet"
        )

    return list(state.topology.values())

@app.get("/api/devices/{hostname}", response_model=DeviceResponse)
async def get_device(hostname: str):
    """Get details for a specific device"""
    state = app.state.app_state

    if hostname not in state.topology:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {hostname} not found"
        )

    return state.topology[hostname]

@app.get("/api/status", response_model=DiscoveryStatus)
async def get_discovery_status():
    """Get current discovery status"""
    return app.state.app_state.discovery_status

@app.websocket("/ws/discovery")
async def discovery_websocket(websocket: WebSocket):
    """WebSocket for real-time discovery updates"""
    state = app.state.app_state
    await websocket.accept()
    state.ws_clients.append(websocket)

    try:
        await websocket.send_text(state.discovery_status.model_dump_json())
        while True:
            await websocket.receive_text()
    except:
        pass
    finally:
        if websocket in state.ws_clients:
            state.ws_clients.remove(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
