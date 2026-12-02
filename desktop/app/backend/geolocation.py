import requests
import socket
import logging
from geopy.distance import geodesic
from backend.config import CAMERA_LATITUDE, CAMERA_LONGITUDE

# Setup logging
logger = logging.getLogger(__name__)

class GeolocationService:
    def __init__(self):
        # Device coordinates are local to the dashboard, not a fixed server city.
        self.camera_location = None
        self.camera_city = None
        self.camera_country = None
        
    def get_camera_location_info(self):
        """Get camera location information."""
        return {
            'latitude': self.camera_location[0] if self.camera_location else None,
            'longitude': self.camera_location[1] if self.camera_location else None,
            'city': self.camera_city,
            'country': self.camera_country,
            'auto_detected': False
        }
        
    def get_client_ip(self, request):
        """Extract client IP from request."""
        # Check for forwarded headers (proxy/load balancer)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        
        # Fallback to direct connection
        client_host = request.client.host if hasattr(request, 'client') else None
        return client_host or "127.0.0.1"
    
    def get_ip_geolocation(self, ip_address):
        """
        Get geolocation data for IP address using free IP geolocation API.
        Returns: (latitude, longitude, city, country) or None
        """
        try:
            # Use free ip-api.com service
            response = requests.get(f"http://ip-api.com/json/{ip_address}", timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                
                if data.get('status') == 'success':
                    return {
                        'latitude': data.get('lat'),
                        'longitude': data.get('lon'),
                        'city': data.get('city'),
                        'country': data.get('country'),
                        'isp': data.get('isp'),
                        'ip': ip_address
                    }
                else:
                    logger.error(f"Geolocation API error: {data.get('message')}")
                    return None
            else:
                logger.error(f"Geolocation request failed: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting IP geolocation: {e}")
            return None
    
    def calculate_distance(self, user_lat, user_lon):
        """
        Calculate distance between user and camera in meters.
        Returns: distance in meters
        """
        try:
            if self.camera_location is None:
                return None
            user_location = (user_lat, user_lon)
            distance = geodesic(user_location, self.camera_location).meters
            return round(distance, 2)
        except Exception as e:
            logger.error(f"Error calculating distance: {e}")
            return None
    
    def is_within_radius(self, user_lat, user_lon, radius_meters=500):
        """
        Check if user is within specified radius of camera.
        Returns: (is_within, distance_in_meters)
        """
        distance = self.calculate_distance(user_lat, user_lon)
        if distance is not None:
            return distance <= radius_meters, distance
        return False, None
    
    def get_distance_warning_level(self, distance):
        """
        Get warning level based on distance.
        Returns: "SAFE", "WARNING", "DANGER"
        """
        if distance is None:
            return "UNKNOWN"
        elif distance < 200:
            return "DANGER"
        elif distance < 500:
            return "WARNING"
        else:
            return "SAFE"
