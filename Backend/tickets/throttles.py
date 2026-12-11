"""Límites de tasa para POST público de tickets (anónimos)."""
from rest_framework.throttling import AnonRateThrottle


class TicketAnonBurstThrottle(AnonRateThrottle):
    scope = 'ticket_anon_burst'

    def allow_request(self, request, view):
        if getattr(request.user, 'is_authenticated', False):
            return True
        return super().allow_request(request, view)


class TicketAnonHourThrottle(AnonRateThrottle):
    scope = 'ticket_anon_hour'

    def allow_request(self, request, view):
        if getattr(request.user, 'is_authenticated', False):
            return True
        return super().allow_request(request, view)
