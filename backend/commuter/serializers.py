from rest_framework import serializers
from .models import (FavouriteRoute, FavouriteStop, SavedJourney, PassApplication,
                     TransportPass, Complaint, Feedback, Incident)


class FavouriteRouteSerializer(serializers.ModelSerializer):
    class Meta:
        model = FavouriteRoute
        fields = ["id", "route", "created_at"]


class FavouriteStopSerializer(serializers.ModelSerializer):
    class Meta:
        model = FavouriteStop
        fields = ["id", "stop", "created_at"]


class SavedJourneySerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedJourney
        fields = ["id", "source_stop", "destination_stop", "label", "created_at"]


class PassApplicationSerializer(serializers.ModelSerializer):
    applicant_name = serializers.CharField(source="user.full_name", read_only=True)
    applicant_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = PassApplication
        fields = ["id", "user", "applicant_name", "applicant_email",
                  "organisation", "reason", "status", "created_at", "reviewed_at"]


class TransportPassSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransportPass
        fields = ["id", "user", "organisation", "qr_token", "valid_from", "valid_until", "is_active", "created_at"]


class ComplaintSerializer(serializers.ModelSerializer):
    reporter_name = serializers.CharField(source="user.full_name", read_only=True)
    reporter_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Complaint
        fields = ["id", "user", "reporter_name", "reporter_email", "organisation",
                  "category", "subject", "description", "status", "resolution_note", "created_at"]


class FeedbackSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number", read_only=True, allow_null=True
    )

    class Meta:
        model = Feedback
        fields = ["id", "user", "user_name", "vehicle", "vehicle_registration",
                  "rating", "comment", "created_at"]


class IncidentSerializer(serializers.ModelSerializer):
    reporter_name = serializers.CharField(source="reporter.full_name", read_only=True)
    reporter_email = serializers.EmailField(source="reporter.email", read_only=True)
    vehicle_registration = serializers.CharField(
        source="vehicle.registration_number", read_only=True, allow_null=True
    )

    class Meta:
        model = Incident
        fields = ["id", "reporter", "reporter_name", "reporter_email", "organisation",
                  "vehicle", "vehicle_registration", "type", "description", "created_at"]
