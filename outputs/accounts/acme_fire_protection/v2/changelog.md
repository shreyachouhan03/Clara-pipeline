# Changelog: acme_fire_protection

**Transition:** v1 → v2

## Changes
- business_hours.start: 'None' -> '8am'
- business_hours.end: 'None' -> '5pm'
- business_hours.timezone: 'America/New_York' -> 'America/Chicago'
- services_supported: '['fire protection', 'sprinkler', 'alarm', 'maintenance', 'monitoring', 'suppression']' -> '['sprinkler', 'alarm']'
- emergency_definition: '['fire alarm', 'emergency']' -> '['emergency']'
- emergency_routing_rules.primary_contact: 'None' -> '214-555-0198'
- integration_constraints: '[]' -> '['never create sprinkler jobs in ServiceTrade automatically']'