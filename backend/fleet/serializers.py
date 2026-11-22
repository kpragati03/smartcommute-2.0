from rest_framework import serializers
from .models import Route, Stop, Vehicle, Driver, Schedule, Trip, Device


class RouteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Route
        fields = ["id", "organisation", "name", "start_point", "end_point",
                  "total_distance_km", "polyline", "is_active"]
        extra_kwargs = {"organisation": {"required": False}}


class StopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Stop
        fields = ["id", "route", "name", "order", "distance_from_start_km", "latitude", "longitude"]


class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = ["id", "organisation", "registration_number", "capacity", "status",
                  "current_route", "current_latitude", "current_longitude",
                  "distance_covered_km", "speed_kmph", "passengers_onboard", "last_updated"]
        extra_kwargs = {"organisation": {"required": False}}


class DriverSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = Driver
        fields = ["id", "user", "user_email", "full_name", "user_name",
                  "organisation", "license_number", "phone", "status"]
        extra_kwargs = {"user": {"required": False}, "organisation": {"required": False}}


class ScheduleSerializer(serializers.ModelSerializer):
    route_name = serializers.CharField(source="route.name", read_only=True)

    class Meta:
        model = Schedule
        fields = ["id", "route", "route_name", "departure_time", "days_of_week"]


class TripSerializer(serializers.ModelSerializer):
    route_name = serializers.CharField(source="route.name", read_only=True)
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    driver_name = serializers.SerializerMethodField()

    class Meta:
        model = Trip
        fields = ["id", "route", "route_name", "vehicle", "vehicle_registration",
                  "driver", "driver_name", "scheduled_start",
                  "actual_start", "actual_end", "status", "delay_minutes", "notes"]

    def get_driver_name(self, obj):
        if not obj.driver:
            return None
        return obj.driver.user.full_name or obj.driver.user.email


class DeviceSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)

    class Meta:
        model = Device
        fields = ["id", "vehicle", "vehicle_registration", "name", "is_active", "last_seen", "created_at"]
