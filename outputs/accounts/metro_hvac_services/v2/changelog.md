# Changelog: metro_hvac_services

**Transition:** v1 → v2

## Changes
- business_hours.days: 'None' -> '['Monday', 'Saturday']'
- business_hours.start: 'None' -> '7am'
- business_hours.end: 'None' -> '7pm'
- services_supported: '['hvac', 'maintenance']' -> '['hvac', 'inspection', 'maintenance']'
- emergency_routing_rules.primary_contact: 'None' -> '312-555-0155'
- integration_constraints: '[]' -> '["Don't schedule inspections automatically"]'