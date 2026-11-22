"""Wave-2 fleet tests: telemetry throttling + audit-log writes."""
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.settings import api_settings
from rest_framework.test import APITestCase

from core.models import AuditLog, Membership, Organisation, User
from fleet.models import Device, Driver, Route, Trip, Vehicle, hash_device_key


class TelemetryThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.org = Organisation.objects.create(name="Throttle Org")
        self.route = Route.objects.create(
            organisation=self.org, name="THR", start_point="A", end_point="B", total_distance_km=10
        )
        self.vehicle = Vehicle.objects.create(
            organisation=self.org, registration_number="THR-001", capacity=40, current_route=self.route
        )
        self.raw_key = "throttle-test-key-xyz"
        Device.objects.create(vehicle=self.vehicle, device_key_hash=hash_device_key(self.raw_key))

    def tearDown(self):
        cache.clear()

    def _payload(self):
        return {"latitude": 31.25, "longitude": 75.70, "distance_covered_km": 1.0,
                "speed_kmph": 20.0, "passengers_onboard": 5}

    @override_settings(REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
        "PAGE_SIZE": 20,
        "DEFAULT_THROTTLE_RATES": {"telemetry": "3/min"},
    })
    def test_telemetry_throttled_after_limit(self):
        # DRF caches api_settings; reload so the override rate applies.
        api_settings.reload()
        try:
            for _ in range(3):
                r = self.client.post("/api/v1/devices/telemetry/", self._payload(),
                                     format="json", HTTP_X_DEVICE_KEY=self.raw_key)
                self.assertEqual(r.status_code, 201)
            r = self.client.post("/api/v1/devices/telemetry/", self._payload(),
                                 format="json", HTTP_X_DEVICE_KEY=self.raw_key)
            self.assertEqual(r.status_code, 429)
        finally:
            api_settings.reload()
            cache.clear()

    def test_throttle_is_per_device(self):
        """A different device key has its own budget (keyed by key hash)."""
        other_vehicle = Vehicle.objects.create(
            organisation=self.org, registration_number="THR-002", capacity=40, current_route=self.route
        )
        other_key = "throttle-other-key-abc"
        Device.objects.create(vehicle=other_vehicle, device_key_hash=hash_device_key(other_key))
        r = self.client.post("/api/v1/devices/telemetry/", self._payload(),
                             format="json", HTTP_X_DEVICE_KEY=other_key)
        self.assertEqual(r.status_code, 201)


class AuditLogFleetTests(APITestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name="Audit Org")
        self.route = Route.objects.create(
            organisation=self.org, name="AR", start_point="A", end_point="B", total_distance_km=10
        )
        self.admin = User.objects.create_user(email="aadmin@test.com", password="Password@1")
        Membership.objects.create(user=self.admin, organisation=self.org, role="org_admin")
        self.driver_user = User.objects.create_user(email="adriver@test.com", password="Password@1")
        Membership.objects.create(user=self.driver_user, organisation=self.org, role="driver")
        self.driver = Driver.objects.create(user=self.driver_user, organisation=self.org)

    def _auth(self, user):
        r = self.client.post(
            "/api/v1/auth/login/", {"email": user.email, "password": "Password@1"}, format="json"
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")

    def test_vehicle_create_and_delete_write_audit(self):
        self._auth(self.admin)
        r = self.client.post("/api/v1/vehicles/", {
            "organisation": self.org.id, "registration_number": "AUD-001", "capacity": 40, "status": "active",
        }, format="json")
        self.assertEqual(r.status_code, 201)
        vid = r.data["id"]
        self.assertTrue(AuditLog.objects.filter(action="vehicle_created", object_id=str(vid)).exists())
        r = self.client.delete(f"/api/v1/vehicles/{vid}/")
        self.assertEqual(r.status_code, 204)
        self.assertTrue(AuditLog.objects.filter(action="vehicle_deleted", object_id=str(vid)).exists())

    def test_device_create_writes_audit(self):
        vehicle = Vehicle.objects.create(
            organisation=self.org, registration_number="AUD-002", capacity=40, current_route=self.route
        )
        self._auth(self.admin)
        r = self.client.post("/api/v1/devices/", {"vehicle": vehicle.id}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertIn("device_key", r.data)
        self.assertTrue(AuditLog.objects.filter(action="device_created").exists())

    def test_trip_start_end_write_audit(self):
        vehicle = Vehicle.objects.create(
            organisation=self.org, registration_number="AUD-003", capacity=40, current_route=self.route
        )
        trip = Trip.objects.create(
            route=self.route, vehicle=vehicle, driver=self.driver,
            scheduled_start=timezone.now(), status="scheduled",
        )
        self._auth(self.driver_user)
        r = self.client.post(f"/api/v1/driver/trips/{trip.id}/start/", {}, format="json")
        self.assertEqual(r.status_code, 200)
        r = self.client.post(f"/api/v1/driver/trips/{trip.id}/end/", {}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="trip_started", object_id=str(trip.id)).exists())
        self.assertTrue(AuditLog.objects.filter(action="trip_ended", object_id=str(trip.id)).exists())


class AdminOperationsTests(APITestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name="Ops Org")
        self.other_org = Organisation.objects.create(name="Other Ops Org")
        self.admin = User.objects.create_user(email="opsadmin@test.com", password="Password@1", full_name="Ops Admin")
        Membership.objects.create(user=self.admin, organisation=self.org, role="org_admin")
        self.commuter = User.objects.create_user(email="opscomm@test.com", password="Password@1", full_name="Commuter User")
        Membership.objects.create(user=self.commuter, organisation=self.org, role="commuter")
        self.new_user = User.objects.create_user(email="newdriver@test.com", password="Password@1", full_name="New Driver")

    def _auth(self, user):
        r = self.client.post(
            "/api/v1/auth/login/", {"email": user.email, "password": "Password@1"}, format="json"
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")

    def test_create_vehicle_and_route_without_organisation_in_payload(self):
        self._auth(self.admin)
        rv = self.client.post("/api/v1/vehicles/", {
            "registration_number": "OPS-101", "capacity": 45, "status": "active",
        }, format="json")
        self.assertEqual(rv.status_code, 201)
        self.assertEqual(rv.data["organisation"], self.org.id)

        rr = self.client.post("/api/v1/routes/", {
            "name": "Ops Route", "start_point": "Gate", "end_point": "Town",
            "total_distance_km": 10.0, "polyline": [[31.25, 75.70], [31.20, 75.79]], "is_active": True,
        }, format="json")
        self.assertEqual(rr.status_code, 201)
        self.assertEqual(rr.data["organisation"], self.org.id)

        rs = self.client.post("/api/v1/stops/", {
            "route": rr.data["id"], "name": "Gate", "order": 1,
            "distance_from_start_km": 0, "latitude": 31.25, "longitude": 75.70,
        }, format="json")
        self.assertEqual(rs.status_code, 201)

    def test_commuter_cannot_create_vehicle_or_route_without_org(self):
        self._auth(self.commuter)
        rv = self.client.post("/api/v1/vehicles/", {
            "registration_number": "BAD-1", "capacity": 40, "status": "active",
        }, format="json")
        self.assertEqual(rv.status_code, 403)
        rr = self.client.post("/api/v1/routes/", {
            "name": "Bad", "start_point": "A", "end_point": "B", "total_distance_km": 5,
        }, format="json")
        self.assertEqual(rr.status_code, 403)

    def test_link_driver_by_email_and_schedule_trip(self):
        self._auth(self.admin)
        # Unknown email -> 400
        bad = self.client.post("/api/v1/drivers/", {
            "user_email": "nobody@test.com", "license_number": "DL-1", "phone": "999",
        }, format="json")
        self.assertEqual(bad.status_code, 400)

        # Registered user -> 201 + driver membership created
        rd = self.client.post("/api/v1/drivers/", {
            "user_email": "newdriver@test.com", "email": "newdriver@test.com",
            "license_number": "PB-999", "phone": "9876543210",
        }, format="json")
        self.assertEqual(rd.status_code, 201)
        self.assertEqual(rd.data["user_email"], "newdriver@test.com")
        self.assertEqual(rd.data["full_name"], "New Driver")
        self.assertTrue(Membership.objects.filter(user=self.new_user, organisation=self.org, role="driver").exists())

        # Create route + vehicle + trip and verify display fields
        route = Route.objects.create(organisation=self.org, name="R-Ops", start_point="A", end_point="B", total_distance_km=5)
        vehicle = Vehicle.objects.create(organisation=self.org, registration_number="OPS-202", capacity=40)
        rt = self.client.post("/api/v1/trips/", {
            "route": route.id, "vehicle": vehicle.id, "driver": rd.data["id"],
            "scheduled_start": timezone.now().isoformat(),
        }, format="json")
        self.assertEqual(rt.status_code, 201)
        self.assertEqual(rt.data["route_name"], "R-Ops")
        self.assertEqual(rt.data["vehicle_registration"], "OPS-202")
        self.assertEqual(rt.data["driver_name"], "New Driver")

    def test_device_create_with_name_and_deactivate(self):
        vehicle = Vehicle.objects.create(organisation=self.org, registration_number="OPS-303", capacity=40)
        self._auth(self.admin)
        r = self.client.post("/api/v1/devices/", {"vehicle": vehicle.id, "name": "GPS Unit 1"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["name"], "GPS Unit 1")
        self.assertEqual(r.data["vehicle_registration"], "OPS-303")
        did = r.data["id"]

        # Non-admin cannot patch or deactivate
        self._auth(self.commuter)
        self.assertEqual(self.client.patch(f"/api/v1/devices/{did}/", {"is_active": False}, format="json").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/devices/{did}/deactivate/", {}, format="json").status_code, 403)

        # Admin can deactivate via PATCH and POST /deactivate/
        self._auth(self.admin)
        rp = self.client.patch(f"/api/v1/devices/{did}/", {"is_active": False}, format="json")
        self.assertEqual(rp.status_code, 200)
        self.assertFalse(rp.data["is_active"])
        r2 = self.client.post("/api/v1/devices/", {"vehicle": vehicle.id}, format="json")
        rd = self.client.post(f"/api/v1/devices/{r2.data['id']}/deactivate/", {}, format="json")
        self.assertEqual(rd.status_code, 200)
        self.assertFalse(rd.data["is_active"])
