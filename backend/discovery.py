"""
Cisco Network Topology Discovery Module

This module provides functionality to discover network topology by querying Cisco devices
using CDP (Cisco Discovery Protocol) and LLDP (Link Layer Discovery Protocol).
It supports IOS, IOS-XE, and NX-OS devices and handles both username/password and SSH key authentication.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Union, Tuple
import re
from netmiko import ConnectHandler, NetmikoAuthenticationException, NetmikoTimeoutException
from netmiko.ssh_exception import SSHException
from paramiko.ssh_exception import AuthenticationException

@dataclass
class DeviceCredentials:
    """
    Dataclass for storing device connection credentials.

    Attributes:
        hostname (str): Device hostname or IP address
        username (str): SSH username
        password (Optional[str]): SSH password (if using password auth)
        secret (Optional[str]): Enable secret (if needed)
        ssh_key (Optional[str]): Path to SSH private key (if using key auth)
        port (int): SSH port (default: 22)
        device_type (str): Netmiko device type (e.g., 'cisco_ios', 'cisco_nxos')
        timeout (int): Connection timeout in seconds (default: 10)
    """
    hostname: str
    username: str
    password: Optional[str] = None
    secret: Optional[str] = None
    ssh_key: Optional[str] = None
    port: int = 22
    device_type: str = 'cisco_ios'
    timeout: int = 10

@dataclass
class NeighborInfo:
    """
    Dataclass for storing parsed neighbor information from CDP/LLDP output.

    Attributes:
        local_device (str): Hostname of the local device
        neighbor_hostname (str): Hostname of the neighbor device
        neighbor_ip (Optional[str]): Management IP of the neighbor (if available)
        local_interface (str): Local interface connecting to neighbor
        remote_interface (str): Remote interface on neighbor device
        platform (str): Neighbor device platform/OS
        protocol (str): Discovery protocol used (CDP or LLDP)
    """
    local_device: str
    neighbor_hostname: str
    neighbor_ip: Optional[str] = None
    local_interface: str = ''
    remote_interface: str = ''
    platform: str = ''
    protocol: str = ''

@dataclass
class DeviceConnector:
    """
    Handles SSH connections to network devices and command execution.

    Attributes:
        credentials (DeviceCredentials): Device connection credentials
        connection (Optional[ConnectHandler]): Active Netmiko connection
    """
    credentials: DeviceCredentials
    connection: Optional[ConnectHandler] = None

    def connect(self) -> bool:
        """
        Establish SSH connection to the device.

        Returns:
            bool: True if connection succeeded, False otherwise
        """
        try:
            connection_params = {
                'host': self.credentials.hostname,
                'username': self.credentials.username,
                'port': self.credentials.port,
                'device_type': self.credentials.device_type,
                'timeout': self.credentials.timeout,
            }

            if self.credentials.password:
                connection_params['password'] = self.credentials.password
            if self.credentials.secret:
                connection_params['secret'] = self.credentials.secret
            if self.credentials.ssh_key:
                connection_params['use_keys'] = True
                connection_params['key_file'] = self.credentials.ssh_key

            self.connection = ConnectHandler(**connection_params)
            return True
        except (NetmikoAuthenticationException, AuthenticationException) as e:
            print(f"Authentication failed for {self.credentials.hostname}: {str(e)}")
        except (NetmikoTimeoutException, SSHException) as e:
            print(f"Connection failed for {self.credentials.hostname}: {str(e)}")
        except Exception as e:
            print(f"Unexpected error connecting to {self.credentials.hostname}: {str(e)}")

        return False

    def disconnect(self) -> None:
        """Close the SSH connection if it's active."""
        if self.connection and self.connection.is_alive():
            self.connection.disconnect()

    def send_command(self, command: str) -> Optional[str]:
        """
        Execute a command on the connected device.

        Args:
            command (str): Command to execute

        Returns:
            Optional[str]: Command output if successful, None otherwise
        """
        if not self.connection or not self.connection.is_alive():
            if not self.connect():
                return None

        try:
            return self.connection.send_command(command)
        except Exception as e:
            print(f"Error executing command '{command}' on {self.credentials.hostname}: {str(e)}")
            return None

    def get_hostname(self) -> Optional[str]:
        """
        Get the device's hostname.

        Returns:
            Optional[str]: Device hostname if successful, None otherwise
        """
        output = self.send_command('show running-config | include hostname')
        if output:
            match = re.search(r'hostname (\S+)', output)
            if match:
                return match.group(1)
        return None

    def get_cdp_neighbors(self) -> Optional[str]:
        """Get CDP neighbors detail output."""
        return self.send_command('show cdp neighbors detail')

    def get_lldp_neighbors(self) -> Optional[str]:
        """Get LLDP neighbors detail output."""
        return self.send_command('show lldp neighbors detail')

class CDPLLDPParser:
    """
    Parses CDP and LLDP output into NeighborInfo objects.

    This class contains methods to parse both CDP and LLDP neighbor details
    and extract relevant topology information.
    """

    @staticmethod
    def parse_cdp_output(output: str, local_device: str) -> List[NeighborInfo]:
        """
        Parse CDP neighbor details output into NeighborInfo objects.

        Args:
            output (str): Raw output from 'show cdp neighbors detail'
            local_device (str): Hostname of the local device

        Returns:
            List[NeighborInfo]: List of parsed neighbor information
        """
        neighbors = []
        if not output:
            return neighbors

        # Split output into sections for each neighbor
        neighbor_sections = re.split(r'------------------------+', output)

        for section in neighbor_sections:
            if not section.strip():
                continue

            neighbor = NeighborInfo(local_device=local_device, protocol='CDP')

            # Extract neighbor hostname
            hostname_match = re.search(r'Device ID: (\S+)', section)
            if hostname_match:
                neighbor.neighbor_hostname = hostname_match.group(1)

            # Extract platform
            platform_match = re.search(r'Platform: (\S+ \S+),', section)
            if platform_match:
                neighbor.platform = platform_match.group(1)

            # Extract IP address
            ip_match = re.search(r'IP address: (\S+)', section)
            if ip_match:
                neighbor.neighbor_ip = ip_match.group(1)

            # Extract interface information
            interface_match = re.search(
                r'Interface: (\S+),.*Port ID \(outgoing port\): (\S+)',
                section,
                re.DOTALL
            )
            if interface_match:
                neighbor.local_interface = interface_match.group(1)
                neighbor.remote_interface = interface_match.group(2)

            neighbors.append(neighbor)

        return neighbors

    @staticmethod
    def parse_lldp_output(output: str, local_device: str) -> List[NeighborInfo]:
        """
        Parse LLDP neighbor details output into NeighborInfo objects.

        Args:
            output (str): Raw output from 'show lldp neighbors detail'
            local_device (str): Hostname of the local device

        Returns:
            List[NeighborInfo]: List of parsed neighbor information
        """
        neighbors = []
        if not output:
            return neighbors

        # Split output into sections for each neighbor
        neighbor_sections = re.split(r'------------------------+', output)

        for section in neighbor_sections:
            if not section.strip():
                continue

            neighbor = NeighborInfo(local_device=local_device, protocol='LLDP')

            # Extract neighbor hostname
            hostname_match = re.search(r'Device ID: (\S+)', section)
            if hostname_match:
                neighbor.neighbor_hostname = hostname_match.group(1)

            # Extract platform
            platform_match = re.search(r'System Description:\s+(.+)', section)
            if platform_match:
                neighbor.platform = platform_match.group(1).split('\n')[0].strip()

            # Extract IP address (if available in LLDP)
            ip_match = re.search(r'Management Address: (\S+)', section)
            if ip_match:
                neighbor.neighbor_ip = ip_match.group(1)

            # Extract interface information
            interface_match = re.search(
                r'Local Intf: (\S+).*Port id: (\S+)',
                section,
                re.DOTALL
            )
            if interface_match:
                neighbor.local_interface = interface_match.group(1)
                neighbor.remote_interface = interface_match.group(2)

            neighbors.append(neighbor)

        return neighbors

    @staticmethod
    def get_neighbors(device_connector: DeviceConnector) -> List[NeighborInfo]:
        """
        Get all neighbors (CDP and LLDP) for a device.

        Args:
            device_connector (DeviceConnector): Connected device connector

        Returns:
            List[NeighborInfo]: List of all neighbors found via CDP and LLDP
        """
        neighbors = []

        # Get local device hostname
        local_device = device_connector.get_hostname()
        if not local_device:
            print(f"Could not determine hostname for {device_connector.credentials.hostname}")
            return neighbors

        # Get CDP neighbors
        cdp_output = device_connector.get_cdp_neighbors()
        if cdp_output:
            neighbors.extend(CDPLLDPParser.parse_cdp_output(cdp_output, local_device))

        # Get LLDP neighbors
        lldp_output = device_connector.get_lldp_neighbors()
        if lldp_output:
            neighbors.extend(CDPLLDPParser.parse_lldp_output(lldp_output, local_device))

        return neighbors

def discover_topology_from_seed(seed_credentials: DeviceCredentials) -> Dict[str, List[NeighborInfo]]:
    """
    Discover network topology starting from a seed device.

    Args:
        seed_credentials (DeviceCredentials): Credentials for the seed device

    Returns:
        Dict[str, List[NeighborInfo]]: Dictionary mapping device hostnames to their neighbors
    """
    topology = {}
    visited_devices = set()

    def _discover(device_creds: DeviceCredentials) -> None:
        """Recursive discovery function."""
        connector = DeviceConnector(device_creds)
        if not connector.connect():
            return

        hostname = connector.get_hostname()
        if not hostname or hostname in visited_devices:
            connector.disconnect()
            return

        visited_devices.add(hostname)
        neighbors = CDPLLDPParser.get_neighbors(connector)
        topology[hostname] = neighbors

        connector.disconnect()

        # Recursively discover neighbors
        for neighbor in neighbors:
            if neighbor.neighbor_hostname not in visited_devices:
                neighbor_creds = DeviceCredentials(
                    hostname=neighbor.neighbor_hostname,
                    username=device_creds.username,
                    password=device_creds.password,
                    secret=device_creds.secret,
                    ssh_key=device_creds.ssh_key,
                    device_type=device_creds.device_type
                )
                _discover(neighbor_creds)

    _discover(seed_credentials)
    return topology
