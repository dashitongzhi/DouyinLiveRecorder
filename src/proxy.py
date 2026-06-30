import os
import sys
from urllib.parse import urlparse
from enum import Enum, auto
from dataclasses import dataclass, field
from .utils import logger


class ProxyType(Enum):
    HTTP = auto()
    HTTPS = auto()
    SOCKS = auto()


@dataclass(frozen=True)
class ProxyInfo:
    ip: str = field(default="", repr=True)
    port: str = field(default="", repr=True)

    def __post_init__(self):
        if (self.ip and not self.port) or (not self.ip and self.port):
            raise ValueError("IP or port cannot be empty")

        if (self.ip and self.port) and (not self.port.isdigit() or not (1 <= int(self.port) <= 65535)):
            raise ValueError("Port must be a digit between 1 and 65535")


class ProxyDetector:
    """Detects system proxy settings on Windows and Linux platforms.
    
    On Windows, reads proxy settings from the Windows Registry.
    On Linux, reads proxy settings from environment variables.
    """
    
    def __init__(self):
        if sys.platform.startswith('win'):
            import winreg
            self.winreg = winreg
            self.__path = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
            with winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER) as key_user:
                self.__INTERNET_SETTINGS = winreg.OpenKeyEx(key_user, self.__path, 0, winreg.KEY_ALL_ACCESS)
        else:
            self.__is_windows = False

    def get_proxy_info(self) -> ProxyInfo:
        """Get the current system proxy information.
        
        Returns:
            ProxyInfo: Object containing proxy IP and port.
        """
        if sys.platform.startswith('win'):
            ip, port = self._get_proxy_info_windows()
        else:
            ip, port = self._get_proxy_info_linux()
        return ProxyInfo(ip, port)

    def is_proxy_enabled(self) -> bool:
        """Check if system proxy is enabled.
        
        Returns:
            bool: True if proxy is enabled, False otherwise.
        """
        if sys.platform.startswith('win'):
            return self._is_proxy_enabled_windows()
        else:
            return self._is_proxy_enabled_linux()

    def _get_proxy_info_windows(self) -> tuple[str, str]:
        """Get proxy info from Windows Registry.
        
        Returns:
            tuple: (ip, port) strings, empty strings if not available.
        """
        ip, port = "", ""
        if self._is_proxy_enabled_windows():
            try:
                ip_port = self.winreg.QueryValueEx(self.__INTERNET_SETTINGS, "ProxyServer")[0]
                if ip_port:
                    ip, port = ip_port.split(":")
            except FileNotFoundError as err:
                logger.warning("No proxy information found: %s", err)
            except Exception as err:
                logger.error("An error occurred while getting proxy info: %s", err)
        else:
            logger.debug("No proxy is enabled on the system")
        return ip, port

    def _is_proxy_enabled_windows(self) -> bool:
        """Check if proxy is enabled on Windows.
        
        Returns:
            bool: True if proxy is enabled, False otherwise.
        """
        try:
            if self.winreg.QueryValueEx(self.__INTERNET_SETTINGS, "ProxyEnable")[0] == 1:
                return True
        except FileNotFoundError as err:
            logger.warning("No proxy information found: %s", err)
        except Exception as err:
            logger.error("An error occurred while checking proxy status: %s", err)
        return False

    @staticmethod
    def _get_proxy_info_linux() -> tuple[str, str]:
        """Get proxy info from environment variables.
        
        Checks HTTP_PROXY, HTTPS_PROXY, and FTP_PROXY environment variables
        (also supports lowercase versions).
        
        Returns:
            tuple: (ip, port) strings, empty strings if not available.
        """
        proxies = {
            'http': os.getenv('http_proxy') or os.getenv('HTTP_PROXY'),
            'https': os.getenv('https_proxy') or os.getenv('HTTPS_PROXY'),
            'ftp': os.getenv('ftp_proxy') or os.getenv('FTP_PROXY')
        }
        ip = port = ""
        for proto, proxy in proxies.items():
            if proxy:
                ip, port = ProxyDetector._parse_proxy_url(proxy, proto)
                break
        return ip, port

    @staticmethod
    def _parse_proxy_url(proxy: str, default_scheme: str = 'http') -> tuple[str, str]:
        proxy = proxy.strip()
        if not proxy:
            return "", ""

        parsed = urlparse(proxy if '://' in proxy else f'{default_scheme}://{proxy}')
        hostname = parsed.hostname or ""
        try:
            port = str(parsed.port or ProxyDetector._default_port(parsed.scheme))
        except ValueError as err:
            logger.warning("Invalid proxy port in %s: %s", proxy, err)
            return "", ""
        return hostname, port if hostname else ""

    @staticmethod
    def _default_port(scheme: str) -> int:
        return {
            'http': 80,
            'https': 443,
            'ftp': 21,
        }.get(scheme, 80)

    def _is_proxy_enabled_linux(self) -> bool:
        """Check if proxy is enabled on Linux.
        
        Returns:
            bool: True if any proxy environment variable is set, False otherwise.
        """
        proxies = self._get_proxy_info_linux()
        return any(proxy != '' for proxy in proxies)
