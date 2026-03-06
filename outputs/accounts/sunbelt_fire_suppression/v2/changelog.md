# Changelog: sunbelt_fire_suppression

**Transition:** v1 → v2

## Changes
- business_hours.days: 'None' -> '['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']'
- business_hours.start: 'None' -> '7:30am'
- business_hours.end: 'None' -> '5:30pm'
- office_address: 'None' -> '3400 Peachtree Road NE, Atlanta'
- emergency_definition: '['system failure', 'urgent']' -> '['emergency']'
- emergency_routing_rules.primary_contact: 'None' -> '404-555-0122'
- integration_constraints: '[]' -> '['do not auto-create, those need proper scoping']'