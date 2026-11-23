"""Wave-2 SaaS tests: subscription upgrade writes an audit entry."""
from rest_framework.test import APITestCase

from core.models import AuditLog, Membership, Organisation, User
from saas.models import SubscriptionPlan


class SubscriptionAuditTests(APITestCase):
    def test_upgrade_writes_audit(self):
        org = Organisation.objects.create(name="SaaS Audit Org")
        plan = SubscriptionPlan.objects.create(name="GrowthTest", max_vehicles=25, price_monthly=2999)
        admin = User.objects.create_user(email="saas@test.com", password="Password@1")
        Membership.objects.create(user=admin, organisation=org, role="org_admin")
        r = self.client.post("/api/v1/auth/login/", {"email": "saas@test.com", "password": "Password@1"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        r = self.client.post("/api/v1/subscription/upgrade/", {"plan_id": plan.id}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="subscription_upgraded", organisation=org).exists())

        inv_r = self.client.get("/api/v1/subscription/invoices/")
        self.assertEqual(inv_r.status_code, 200)
        self.assertEqual(len(inv_r.data), 1)
        self.assertEqual(inv_r.data[0]["plan_name"], "GrowthTest")
        self.assertEqual(inv_r.data[0]["status"], "pending")

        # Switching again preserves the historical plan_name on earlier invoices
        plan2 = SubscriptionPlan.objects.create(name="EnterpriseTest", max_vehicles=1000, price_monthly=9999)
        self.client.post("/api/v1/subscription/upgrade/", {"plan_id": plan2.id}, format="json")
        inv_r2 = self.client.get("/api/v1/subscription/invoices/")
        self.assertEqual([x["plan_name"] for x in inv_r2.data], ["EnterpriseTest", "GrowthTest"])

    def test_platform_admin_without_org_gets_400_on_upgrade(self):
        plan = SubscriptionPlan.objects.create(name="StarterTest", max_vehicles=5, price_monthly=999)
        padmin = User.objects.create_user(email="padmin@test.com", password="Password@1", is_platform_admin=True)
        r = self.client.post("/api/v1/auth/login/", {"email": "padmin@test.com", "password": "Password@1"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        up = self.client.post("/api/v1/subscription/upgrade/", {"plan_id": plan.id}, format="json")
        self.assertEqual(up.status_code, 400)
