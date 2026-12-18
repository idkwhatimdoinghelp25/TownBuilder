"""Name-first generic houses. No naming changes or real-architecture claims."""
from copy import deepcopy
import math
from . import core, matching, planner, presentation


def indoor(tags):
    """Exclude explicit outdoor features; retain building/business premises."""
    if tags.get('building') not in (None, 'no', 'roof'):
        return True
    if tags.get('leisure') in {'park', 'pitch', 'playground', 'garden', 'nature_reserve', 'track', 'golf_course', 'recreation_ground'}:
        return False
    if tags.get('amenity') in {'parking', 'charging_station', 'fuel', 'grave_yard', 'marketplace', 'bbq', 'fountain', 'shelter', 'car_wash'}:
        return False
    if tags.get('tourism') in {'viewpoint', 'picnic_site', 'camp_site', 'caravan_site', 'artwork'}:
        return False
    if any(tags.get(k) not in (None, '', 'no', 'vacant') for k in ('shop', 'office', 'craft', 'healthcare', 'club')):
        return True
    return (tags.get('amenity') in {'cafe', 'restaurant', 'fast_food', 'pub', 'bar', 'bank', 'pharmacy', 'doctors',
        'dentist', 'clinic', 'hospital', 'school', 'kindergarten', 'college', 'university', 'library', 'community_centre',
        'townhall', 'police', 'fire_station', 'post_office', 'place_of_worship', 'cinema', 'theatre', 'courthouse', 'childcare', 'social_facility'}
        or tags.get('tourism') in {'hotel', 'motel', 'hostel', 'guest_house', 'museum', 'gallery', 'information'}
        or tags.get('leisure') in {'fitness_centre', 'sports_centre', 'bowling_alley'})


def rectangle(point, scale=1):
    x, y = point
    return {'polygons': [{'outer': [(x-4*scale, y-5*scale), (x+4*scale, y-5*scale),
        (x+4*scale, y+5*scale), (x-4*scale, y+5*scale)], 'holes': []}]}


def fits(shape, occupied, unsupported, radius):
    box = matching.bounds(shape)
    if any(abs(v) >= radius for p in planner.shape_points(shape) for v in p):
        return False
    if any(item.get('bounds') is None or matching.bounds_overlap(box, item['bounds']) for item in unsupported):
        return False
    return not any(planner.pair_overlap(shape, other) for other in occupied)


def plan(records, config, existing, unsupported=(), default_height=3, places=None):
    planner.height_for({}, default_height)
    inventory = core.inventory(records, config['origin'], config['half_extent_m'])
    places = deepcopy(inventory['places'] if places is None else places)
    if len(places) * (len(existing) + len(places) + len(unsupported) + 1) > planner.MAX_COMPARISONS:
        raise ValueError('Name/scene comparison budget exceeded; no additions made')
    occupied = [item['footprint'] for item in existing.values()]
    # Reserve a minimum house-sized gap around later uncovered names. A greedy
    # large house must not strand the next name just beyond its wall.
    places.sort(key=lambda p: p['id'])
    future_points = {}
    for item in places:
        if not indoor(item.get('tags', {})):
            continue
        try:
            position = item.get('placement_xy')
            if position is None:
                position, _ = presentation.anchor(item['geometry'])
            if not any(core.contains(position, shape) != 'outside' for shape in occupied):
                future_points[item['id']] = position
        except (KeyError, ValueError):
            continue
    entries, unresolved = [], []
    for place in places:
        future_points.pop(place['id'], None)
        point = place.get('placement_xy')
        if point is None:
            try:
                point, _ = presentation.anchor(place['geometry'])
            except (KeyError, ValueError):
                unresolved.append({'name': place['name'], 'reason': 'No usable name location'})
                continue
        if len(point) != 2 or not all(type(v) in (float, int) and math.isfinite(v) for v in point):
            raise ValueError('Invalid named place location')
        if any(abs(v) >= config['half_extent_m'] for v in point):
            continue
        named = {'id': place['id'], 'name': place['name'], 'point_xy': point,
                 'association': 'Generic house at named premise; no architecture inferred'}
        entry = {'source_id': 'namefill/' + place['id'], 'shape': rectangle(point),
            'source_tags': place.get('tags', {}), 'source_provider': 'Estimated named-premise placeholder',
            'associated_places': [named], 'overlaps': [], 'anchor_xy': point,
            'anchor_basis': 'Existing name marker position; not moved or renamed',
            'export_approved': False, 'identity': 'Generic estimated house, not verified building footprint',
            'estimated_placeholder': True, 'status': 'candidate_missing_footprint'}
        entries.append(entry)
        if not indoor(place.get('tags', {})):
            entry['status'] = 'outdoor_or_unclassified_name_skipped'
            continue
        # Actual occupied point, not source-footprint coverage or bbox overlap.
        covered = [name for name, item in existing.items() if core.contains(point, item['footprint']) != 'outside']
        if covered:
            entry['status'] = 'existing_building_at_name'
            entry['existing_objects'] = covered
            entry['existing_hidden_objects'] = [name for name in covered if existing[name].get('hidden')]
            continue
        shared = next((other for other in entries[:-1] if other['status'] == 'candidate_missing_footprint'
                       and core.contains(point, other['shape']) != 'outside'), None)
        if shared:
            shared['associated_places'].append(named)
            entry['status'] = 'shared_new_placeholder'
            entry['shared_source_id'] = shared['source_id']
            continue
        for scale in (1, .75, .5, .25):
            shape = rectangle(point, scale)
            strands_name = any(core.contains(position, shape) == 'outside'
                and planner.pair_overlap(shape, rectangle(position, .25)) for position in future_points.values())
            if not strands_name and fits(shape, occupied, unsupported, config['half_extent_m']):
                entry.update(shape=shape, placeholder_scale=scale)
                occupied.append(shape)
                break
        else:
            entry['status'] = 'no_clear_space_at_name_review'
            continue
        entry['height_m'], entry['height_basis'] = planner.height_for({}, default_height)
    report = {'tool': planner.OWNER, 'version': planner.VERSION, 'mode': 'NAME_FIRST_GENERIC_HOUSES',
        'map': config, 'buildings': entries, 'unassociated_places': [],
        'unresolved_places': inventory['unresolved_geometry'] + unresolved,
        'source_geometry_errors': inventory['geometry_errors'], 'unsupported_scene_objects': list(unsupported),
        'source_coverage': 'Current named-place markers when available, otherwise coordinate-routed OSM names',
        'export_approved': False, 'limitations': ['Generic estimated sizes/heights, not surveyed footprints',
        'Names, original buildings, Master and export hierarchy are not changed',
        'Road/terrain conflicts remain explicit review cases, never placed off the named location']}
    planner.recount(report)
    return report