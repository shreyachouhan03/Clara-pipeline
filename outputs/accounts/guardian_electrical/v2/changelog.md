# Changelog: guardian_electrical

**Transition:** v1 → v2

## Changes
- business_hours.days: 'None' -> '['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']'
- business_hours.start: 'None' -> '7am'
- business_hours.end: 'None' -> '6pm'
- business_hours.timezone: 'None' -> 'America/Denver'
- office_address: 'None' -> '875 North Industrial Parkway, Phoenix'
- emergency_routing_rules.primary_contact: 'None' -> '602-555-0211'
- integration_constraints: '[]' -> '["don't observe daylight saving, so it's always MST", "don't create jobs"]'