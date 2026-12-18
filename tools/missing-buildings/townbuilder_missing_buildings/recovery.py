"""Add Microsoft uncovered-footprint candidates to the OSM audit.

Subtracts existing geometry and OSM source outlines. Never suppresses, replaces,
deletes or modifies originals. All new geometry remains preview only.
"""
import math
from . import core, difference, matching, planner


def add_microsoft(report, records, config, existing, unsupported, features, default_height=3.0):
    inventory = core.inventory(records, config['origin'], config['half_extent_m'])
    if len(features) * (len(existing) + len(inventory['building_footprints']) + 1) > 8_000_000:
        raise ValueError('Map exceeds Microsoft comparison budget; no scene additions made')
    source_blockers = [difference.normalized(shape) for shape in inventory['building_footprints'].values()]
    existing_shapes = [difference.normalized(item['footprint']) for item in existing.values()]
    occupied = existing_shapes + source_blockers
    occupied_bounds = [matching.bounds(shape) for shape in occupied]
    remaining_sources = []
    for sid, feature in sorted(features.items()):
        shape = difference.normalized(feature['shape'])
        box = matching.bounds(shape)
        names = []
        for place in inventory['places']:
            tags = place['tags']
            if tags.get('leisure') in ('park', 'pitch', 'playground', 'garden', 'nature_reserve') or tags.get('amenity') in ('parking', 'charging_station'):
                continue
            if 'point' in place['geometry'] and core.contains(place['geometry']['point'], shape) == 'inside':
                names.append({'id': place['id'], 'name': place['name'],
                    'association': 'point_inside_microsoft_predicted_footprint', 'lifecycle': place['lifecycle'],
                    'point_xy': place['geometry']['point']})
        entry = {'source_id': sid, 'shape': shape, 'source_tags': {},
            'associated_places': names, 'source_provider': 'Microsoft ML',
            'source_release': feature.get('source_release'), 'source_url': feature.get('source_url'),
            'source_properties': feature.get('properties', {}), 'overlaps': [],
            'status': 'microsoft_source_review', 'export_approved': False,
            'identity': 'Predicted building footprint, not verified tenancy or appearance'}
        report['buildings'].append(entry)
        if any(abs(value) >= config['half_extent_m'] - 1e-5 for point in planner.shape_points(shape) for value in point):
            entry['status'] = 'boundary_crossing_review'
            continue
        if len(shape['polygons']) != 1 or shape['polygons'][0]['holes']:
            entry['status'] = 'complex_footprint_review'
            continue
        try:
            blockers = [item['object'] for item in unsupported if item.get('bounds') is None or matching.bounds_overlap(box, item['bounds'])]
            if blockers:
                entry.update(status='unsupported_scene_object_review', blockers=blockers)
                continue
            # If one original already covers >=95%, do not add thin ML border strips.
            nearby_existing = [item for item in existing_shapes if matching.bounds_overlap(box, matching.bounds(item))]
            scores = [matching.similarity(shape, item) for item in nearby_existing]
            entry['overlaps'] = [score for score in scores if score['intersection_m2'] > 1e-5]
            if any(score['source_coverage'] >= .95 for score in scores):
                entry['status'] = 'existing_building_covered'
                continue
            local_blockers = [item for item, bounds in zip(occupied, occupied_bounds) if matching.bounds_overlap(box, bounds)]
            pieces = difference.subtract(shape, local_blockers, min_piece_area=.25)
            area = sum(abs(core.signed_area(piece)) for piece in pieces)
            entry.update(source_area_m2=matching.area(shape), uncovered_area_m2=area,
                subtracted_area_m2=matching.area(shape)-area,
                subtraction_basis='Existing supported footprints, every OSM source footprint and earlier Microsoft recovery pieces')
            # Avoid seam/sliver filling from small source-registration differences.
            if area < max(4.0, .05 * matching.area(shape)):
                entry['status'] = 'covered_or_small_difference_review'
                continue
            height = feature.get('properties', {}).get('height')
            if type(height) in (int, float) and math.isfinite(height) and 2 <= height <= 100:
                entry.update(height_m=float(height), height_basis='Microsoft ML predicted height; not surveyed')
            else:
                entry['height_m'], entry['height_basis'] = planner.height_for({}, default_height)
            recovered = difference.as_shape(pieces)
            # Validate residual area and overlap, not just a visually plausible cut.
            for blocker in local_blockers:
                if matching.intersection(recovered, blocker) > .01:
                    raise ValueError('Residual geometry overlaps protected footprint beyond 0.01 m² tolerance')
            entry.update(status='candidate_missing_footprint', recovery_pieces=pieces,
                         recovered_shape=recovered,
                         anchor_xy=tuple(sum(point[i] for point in max(pieces, key=lambda piece: abs(core.signed_area(piece)))) /
                                         len(max(pieces, key=lambda piece: abs(core.signed_area(piece)))) for i in (0, 1)),
                         anchor_basis='Interior of largest uncovered convex patch; not an entrance',
                         preview_topology='Convex placeholder prisms, shared base/top, internal partition walls; NOT export-ready')
            uncovered_names = []
            for name in names:
                place = next(place for place in inventory['places'] if place['id'] == name['id'])
                if core.contains(place['geometry']['point'], recovered) == 'inside':
                    uncovered_names.append(name)
            entry['associated_places_in_uncovered_area'] = uncovered_names
            occupied.append(recovered)
            occupied_bounds.append(matching.bounds(recovered))
            remaining_sources.append(sid)
        except (ValueError, RuntimeError) as exc:
            entry.update(status='geometry_comparison_review', error=str(exc))
    claimed = {p['id'] for entry in report['buildings'] for p in entry['associated_places']}
    report['unassociated_places'] = [place for place in report['unassociated_places'] if place['id'] not in claimed]
    report['source_coverage'] = 'OSM + Microsoft predicted footprints; neither guarantees real-world completeness'
    report['limitations'] = ['No outline means no invented building',
        'Microsoft is machine-predicted geometry; not surveyed, not confirmed business premises',
        'Recovered shape may be a shared block, not separate tenant buildings',
        'Preview may have internal partition walls; no export approval',
        'No Google imagery traced/downloaded; no original buildings modified']
    planner.recount(report)
    return report


def compact(report, max_bytes=60000):
    """Bounded summary safe for chat text-file attachments; full report retained."""
    summary = {'tool': report['tool'], 'version': report['version'], 'map': report['map'],
        'counts': report['counts'], 'mode': report.get('mode', 'Footprint recovery'),
        'unmatched_places_total': len(report['unassociated_places']),
        'unmatched_places': [{'name': p['name'], 'reason': p['association']} for p in report['unassociated_places']],
        'named_buildings': [{'names': list(dict.fromkeys(p['name'] for p in e['associated_places'])),
            'status': e['status'], 'source': e['source_id'],
            'recovered_m2': round(e.get('uncovered_area_m2', 0), 1),
            'existing_objects': e.get('existing_objects', [])[:10],
            'hidden_existing_objects': e.get('existing_hidden_objects', [])[:10],
            'names_in_recovered_area': [p['name'] for p in e.get('associated_places_in_uncovered_area', [])],
            **({'error': e['error']} if e.get('error') else {})}
            for e in report['buildings'] if e['associated_places']],
        'truncated': False}
    while len(json_dump(summary).encode('utf-8')) > max_bytes:
        summary['truncated'] = True
        if len(summary['named_buildings']) >= len(summary['unmatched_places']) and summary['named_buildings']:
            summary['named_buildings'].pop()
        elif summary['unmatched_places']:
            summary['unmatched_places'].pop()
        else:
            raise ValueError('Map metadata exceeds compact report budget')
    return json_dump(summary)


def json_dump(value):
    import json
    return json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)