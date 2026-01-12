import React, { useState, useEffect, useRef } from 'react';
import styled from 'styled-components';
import TopologyGraph from './components/TopologyGraph';

// Styled Components
const AppContainer = styled.div`
  display: flex;
  flex-direction: column;
  height: 100vh;
  width: 100vw;
  overflow: hidden;
`;

const Header = styled.header`
  background-color: #2c3e50;
  color: white;
  padding: 1rem;
  text-align: center;
  font-size: 1.5rem;
  font-weight: bold;
`;

const MainLayout = styled.div`
  display: flex;
  flex: 1;
  overflow: hidden;
`;

const Sidebar = styled.aside`
  width: 300px;
  background-color: #f5f5f5;
  padding: 1rem;
  overflow-y: auto;
  border-right: 1px solid #ddd;
`;

const MainContent = styled.main`
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
`;

const RightPanel = styled.aside`
  width: 350px;
  background-color: #f5f5f5;
  padding: 1rem;
  overflow-y: auto;
  border-left: 1px solid #ddd;
`;

const FormGroup = styled.div`
  margin-bottom: 1rem;
`;

const Label = styled.label`
  display: block;
  margin-bottom: 0.5rem;
  font-weight: bold;
`;

const Input = styled.input`
  width: 100%;
  padding: 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
`;

const Select = styled.select`
  width: 100%;
  padding: 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
`;

const Button = styled.button`
  background-color: #3498db;
  color: white;
  border: none;
  padding: 0.5rem 1rem;
  border-radius: 4px;
  cursor: pointer;
  width: 100%;
  font-weight: bold;
  margin-top: 0.5rem;

  &:hover {
    background-color: #2980b9;
  }

  &:disabled {
    background-color: #95a5a6;
    cursor: not-allowed;
  }
`;

const DeviceList = styled.ul`
  list-style: none;
  padding: 0;
  margin: 0;
`;

const DeviceItem = styled.li`
  padding: 0.75rem;
  border-bottom: 1px solid #ddd;
  cursor: pointer;
  background-color: ${props => props.selected ? '#e0f7fa' : 'transparent'};

  &:hover {
    background-color: ${props => props.selected ? '#e0f7fa' : '#f0f0f0'};
  }
`;

const StatusMessage = styled.div`
  padding: 0.75rem;
  margin: 1rem 0;
  border-radius: 4px;
  background-color: ${props => props.type === 'error' ? '#fdecea' : '#e8f5e9'};
  color: ${props => props.type === 'error' ? '#c0392b' : '#27ae60'};
  border: 1px solid ${props => props.type === 'error' ? '#f1c40f' : '#2ecc71'};
`;

const SectionTitle = styled.h3`
  margin-top: 1.5rem;
  margin-bottom: 1rem;
  color: #2c3e50;
  border-bottom: 1px solid #ddd;
  padding-bottom: 0.5rem;
`;

const NeighborItem = styled.div`
  padding: 0.5rem;
  margin: 0.25rem 0;
  background-color: #e0f7fa;
  border-radius: 4px;
`;

const InterfaceItem = styled.div`
  padding: 0.5rem;
  margin: 0.25rem 0;
  background-color: #fff;
  border-radius: 4px;
  border: 1px solid #ddd;
`;

const LoadingSpinner = styled.div`
  display: inline-block;
  width: 20px;
  height: 20px;
  border: 3px solid rgba(0,0,0,.1);
  border-radius: 50%;
  border-top-color: #3498db;
  animation: spin 1s ease-in-out infinite;
  margin-right: 10px;

  @keyframes spin {
    to { transform: rotate(360deg); }
  }
`;

const App = () => {
  // State management
  const [discoveryForm, setDiscoveryForm] = useState({
    seedIp: '',
    username: '',
    password: '',
    deviceType: 'cisco_ios'
  });

  const [topology, setTopology] = useState({
    nodes: [],
    links: []
  });

  const [discoveredDevices, setDiscoveredDevices] = useState([]);
  const [selectedDevice, setSelectedDevice] = useState(null);
  const [discoveryStatus, setDiscoveryStatus] = useState(null);
  const [isDiscovering, setIsDiscovering] = useState(false);
  const [filterText, setFilterText] = useState('');

  // WebSocket reference
  const ws = useRef(null);

  // Handle form input changes
  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setDiscoveryForm(prev => ({
      ...prev,
      [name]: value
    }));
  };

  // Start discovery process
  const startDiscovery = async () => {
    if (!discoveryForm.seedIp || !discoveryForm.username || !discoveryForm.password) {
      setDiscoveryStatus({ type: 'error', message: 'Please fill all required fields' });
      return;
    }

    setIsDiscovering(true);
    setDiscoveryStatus({ type: 'info', message: 'Starting discovery...' });

    try {
      // Initialize WebSocket connection
      ws.current = new WebSocket('ws://localhost:8000/ws/discovery');

      ws.current.onopen = () => {
        console.log('WebSocket connected');
      };

      ws.current.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.status === 'running') {
          setDiscoveryStatus({ type: 'info', message: data.message });
        } else if (data.status === 'complete') {
          setDiscoveryStatus({ type: 'success', message: data.message });
          setIsDiscovering(false);
          fetchTopology();
        } else if (data.status === 'error') {
          setDiscoveryStatus({ type: 'error', message: data.error });
          setIsDiscovering(false);
        }
      };

      ws.current.onerror = (error) => {
        console.error('WebSocket error:', error);
        setDiscoveryStatus({ type: 'error', message: 'WebSocket connection error' });
        setIsDiscovering(false);
      };

      ws.current.onclose = () => {
        console.log('WebSocket disconnected');
      };

      // Start discovery via API
      const response = await fetch('http://localhost:8000/api/discover', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          seed_device: discoveryForm.seedIp,
          username: discoveryForm.username,
          password: discoveryForm.password,
          device_type: discoveryForm.deviceType
        })
      });

      if (!response.ok) {
        throw new Error('Discovery failed to start');
      }

      const result = await response.json();
      console.log('Discovery started:', result);

    } catch (error) {
      console.error('Discovery error:', error);
      setDiscoveryStatus({ type: 'error', message: error.message });
      setIsDiscovering(false);
      if (ws.current) {
        ws.current.close();
      }
    }
  };

  // Fetch topology data
  const fetchTopology = async () => {
    try {
      const response = await fetch('http://localhost:8000/api/topology');
      if (!response.ok) {
        throw new Error('Failed to fetch topology');
      }
      const data = await response.json();
      setTopology(data);
      setDiscoveredDevices(data.nodes);
    } catch (error) {
      console.error('Fetch topology error:', error);
    }
  };

  // Clean up WebSocket on unmount
  useEffect(() => {
    return () => {
      if (ws.current) {
        ws.current.close();
      }
    };
  }, []);

  // Filter devices based on search text
  const filteredDevices = discoveredDevices.filter(device =>
    (device.name || '').toLowerCase().includes(filterText.toLowerCase()) ||
    (device.ip || '').includes(filterText)
  );

  // Handle node selection
  const handleNodeClick = (node) => {
    setSelectedDevice(node);
  };

  // Handle device selection from list
  const handleDeviceSelect = (device) => {
    setSelectedDevice(device);
  };

  return (
    <AppContainer>
      <Header>Network Topology Discovery</Header>

      <MainLayout>
        {/* Sidebar with Discovery Form and Device List */}
        <Sidebar>
          <h2>Discovery</h2>

          <FormGroup>
            <Label htmlFor="seedIp">Seed Device IP</Label>
            <Input
              type="text"
              id="seedIp"
              name="seedIp"
              value={discoveryForm.seedIp}
              onChange={handleInputChange}
              placeholder="192.168.1.1"
            />
          </FormGroup>

          <FormGroup>
            <Label htmlFor="username">Username</Label>
            <Input
              type="text"
              id="username"
              name="username"
              value={discoveryForm.username}
              onChange={handleInputChange}
              placeholder="admin"
            />
          </FormGroup>

          <FormGroup>
            <Label htmlFor="password">Password</Label>
            <Input
              type="password"
              id="password"
              name="password"
              value={discoveryForm.password}
              onChange={handleInputChange}
              placeholder="••••••••"
            />
          </FormGroup>

          <FormGroup>
            <Label htmlFor="deviceType">Device Type</Label>
            <Select
              id="deviceType"
              name="deviceType"
              value={discoveryForm.deviceType}
              onChange={handleInputChange}
            >
              <option value="cisco_ios">Cisco IOS</option>
              <option value="cisco_nxos">Cisco NX-OS</option>
            </Select>
          </FormGroup>

          <Button
            onClick={startDiscovery}
            disabled={isDiscovering}
          >
            {isDiscovering ? (
              <>
                <LoadingSpinner />
                Discovering...
              </>
            ) : 'Start Discovery'}
          </Button>

          {discoveryStatus && (
            <StatusMessage type={discoveryStatus.type}>
              {discoveryStatus.message}
            </StatusMessage>
          )}

          <SectionTitle>Discovered Devices</SectionTitle>

          <FormGroup>
            <Input
              type="text"
              placeholder="Search devices..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
            />
          </FormGroup>

          <DeviceList>
            {filteredDevices.length > 0 ? (
              filteredDevices.map(device => (
                <DeviceItem
                  key={device.id}
                  selected={selectedDevice?.id === device.id}
                  onClick={() => handleDeviceSelect(device)}
                >
                  <div><strong>{device.name}</strong></div>
                  <div>{device.ip || 'No IP'}</div>
                </DeviceItem>
              ))
            ) : (
              <div>No devices discovered yet</div>
            )}
          </DeviceList>
        </Sidebar>

        {/* Main Content with Topology Graph */}
        <MainContent>
          <TopologyGraph
            nodes={topology.nodes}
            links={topology.links}
            onNodeClick={handleNodeClick}
            selectedNode={selectedDevice?.id}
          />
        </MainContent>

        {/* Right Panel with Device Details */}
        <RightPanel>
          {selectedDevice ? (
            <>
              <h2>Device Details</h2>

              <SectionTitle>Basic Info</SectionTitle>
              <div>
                <div><strong>Hostname:</strong> {selectedDevice.name}</div>
                <div><strong>IP Address:</strong> {selectedDevice.ip || 'N/A'}</div>
                <div><strong>Platform:</strong> {selectedDevice.platform || 'Unknown'}</div>
                <div><strong>Group:</strong> {selectedDevice.group === 1 ? 'Discovered' : 'Neighbor Only'}</div>
              </div>

              {selectedDevice.neighbors && selectedDevice.neighbors.length > 0 && (
                <>
                  <SectionTitle>Neighbors</SectionTitle>
                  {selectedDevice.neighbors.map((neighbor, index) => (
                    <NeighborItem key={index}>
                      <div><strong>{neighbor.hostname}</strong> ({neighbor.ip})</div>
                      <div>Local: {neighbor.local_interface}</div>
                      <div>Remote: {neighbor.remote_interface}</div>
                    </NeighborItem>
                  ))}
                </>
              )}

              {selectedDevice.interfaces && selectedDevice.interfaces.length > 0 && (
                <>
                  <SectionTitle>Interfaces</SectionTitle>
                  {selectedDevice.interfaces.map((iface, index) => (
                    <InterfaceItem key={index}>
                      <div><strong>{iface.name}</strong></div>
                      <div>IP: {iface.ip_address || 'Unassigned'}</div>
                      <div>Status: {iface.is_up ? 'Up' : 'Down'}</div>
                    </InterfaceItem>
                  ))}
                </>
              )}
            </>
          ) : (
            <div>Select a device to view details</div>
          )}
        </RightPanel>
      </MainLayout>
    </AppContainer>
  );
};

export default App;
