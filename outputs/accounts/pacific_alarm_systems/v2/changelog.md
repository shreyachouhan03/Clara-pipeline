# Changelog: pacific_alarm_systems

**Transition:** v1 → v2

## Changes
- business_hours.days: 'None' -> '['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']'
- business_hours.start: 'None' -> '8am'
- business_hours.end: 'None' -> '5pm'
- office_address: 'None' -> '2200 First Avenue South, Suite'
- services_supported: '['alarm']' -> '['alarm', 'monitoring']'
- emergency_definition: '['urgent']' -> '['emergency']'
- emergency_routing_rules.primary_contact: 'None' -> '206-555-0133'
- integration_constraints: '[]' -> '['Do not create tickets for scheduled tests']'