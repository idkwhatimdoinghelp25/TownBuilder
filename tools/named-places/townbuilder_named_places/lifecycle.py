"""Pure replacement/link planning and reversible operations, independent of bpy.

These functions do not assert real Blender transaction safety. A Blender adapter
must persist recovery records and verify the resulting graph before release.
"""
import copy
from .core import OWNER


class PreservationError(ValueError):
    pass


def export_collections(state):
    found={state['base']}
    while True:
        added={c for c,r in state['collections'].items() if any(p in found for p in r.get('parents',[]))}
        if added <= found: return sorted(found)
        found.update(added)


def checked_owned(state,col):
    if col not in state['collections']:
        raise PreservationError('Owned output collection missing')
    record=state['collections'][col]
    if record.get('owner')!=OWNER or record.get('children'):
        raise PreservationError('Foreign/nested output; refusing to change it')
    if record.get('cross_scene'):
        raise PreservationError('Output shared with another scene')
    for oid,links in state['links'].items():
        if col in links and (state['object_owners'].get(oid)!=OWNER or set(links)!={col}):
            raise PreservationError('Foreign or multiply linked output object')
    return record


def validate_ledger(state):
    suppressed=state['suppression']
    if suppressed in export_collections(state):
        raise PreservationError('Suppressed originals must remain outside export')
    for oid,record in state['ledger'].items():
        if oid not in state['links'] or set(state['links'][oid])!={suppressed}:
            raise PreservationError('Suppressed original links changed/missing: '+oid)
        if record['map_identity']!=state['map_identity']:
            raise PreservationError('Suppression ledger belongs to another geographic map')


def approve(state,replacements,*,reviewed=False):
    """Return desired state; input untouched. replacements={original: signature}.

    Only originals explicitly matched and individually included by the caller
    are suppressed. Enhancements use an empty replacement set. Geometric match
    confidence and appearance review remain the caller's responsibility.
    """
    if not reviewed: raise PreservationError('Explicit preview review/approval required')
    validate_ledger(state)
    preview=state.get('preview')
    if not preview: raise PreservationError('No preview to approve')
    p=checked_owned(state,preview)
    if p.get('state')!='PREVIEW_NOT_EXPORTED' or p.get('parents')!=['SCENE']:
        raise PreservationError('Preview must be outside export, linked directly under scene')
    if p.get('map_identity')!=state['map_identity']:
        raise PreservationError('Map changed since preview build')
    if not any(preview in links for links in state['links'].values()):
        raise PreservationError('Empty preview cannot replace existing output')
    active=state.get('active')
    if active:
        old=checked_owned(state,active)
        if old.get('state')!='APPROVED' or old.get('parents')!=[state['base']]:
            raise PreservationError('Active output has unexpected state/links')
    for oid,expected_signature in replacements.items():
        if oid not in state['links'] or oid not in state['original_objects']:
            raise PreservationError('Matched original is missing or is not an original building')
        if state['object_owners'].get(oid) not in (None,''):
            raise PreservationError('Cannot suppress another tool’s object')
        if oid in state.get('cross_scene_objects',[]):
            raise PreservationError('Original shared with another scene')
        if state['signatures'].get(oid)!=expected_signature:
            raise PreservationError('Original geometry changed; rebuild/review its match')
        if oid not in state['ledger'] and (not state['links'][oid] or
                any(c not in export_collections(state) for c in state['links'][oid])):
            raise PreservationError('Original has unexpected non-export collection links')
    result=copy.deepcopy(state)
    # Restore originals no longer replaced. This changes only links, preserving
    # their current mesh and edits, not rolling them back to an earlier mesh.
    for oid,record in state['ledger'].items():
        if oid not in replacements:
            if any(c not in state['collections'] for c in record['original_links']):
                raise PreservationError('Original collection missing; restoration requires review')
            result['links'][oid]=list(record['original_links'])
            result['ledger'].pop(oid)
    for oid in replacements:
        if oid not in result['ledger']:
            result['ledger'][oid]={'original_links':list(state['links'][oid]),
                                  'map_identity':state['map_identity']}
        result['links'][oid]=[state['suppression']]
    if active:
        result['collections'][active].update(parents=['SCENE'],state='ARCHIVED_NOT_EXPORTED')
    result['collections'][preview].update(parents=[state['base']],state='APPROVED')
    result.update(active=preview,preview=None)
    result['export_collections']=export_collections(result)
    return result


def revoke(state,*,reviewed=False):
    if not reviewed: raise PreservationError('Explicit revoke confirmation required')
    validate_ledger(state)
    result=copy.deepcopy(state)
    for oid,record in state['ledger'].items():
        if any(c not in state['collections'] for c in record['original_links']):
            raise PreservationError('Original collection missing; no changes made')
        result['links'][oid]=list(record['original_links'])
    if state.get('active'):
        checked_owned(state,state['active'])
        result['collections'][state['active']].update(parents=['SCENE'],state='ARCHIVED_NOT_EXPORTED')
    result.update(ledger={},active=None)
    result['export_collections']=export_collections(result)
    return result


def rebuild_preview(state,new_collection,new_objects,*,build_success):
    """Only adopt a fully built nonempty stage; preserve previous edited previews."""
    if not build_success or not new_objects:
        return copy.deepcopy(state)
    if new_collection in state['collections'] or any(o in state['links'] for o in new_objects):
        raise PreservationError('Stage/object identity collision; no duplicate output permitted')
    result=copy.deepcopy(state)
    old=state.get('preview')
    if old:
        checked_owned(state,old)
        if state['collections'][old].get('parents')!=['SCENE']:
            raise PreservationError('Old preview has unexpected export links')
        result['collections'][old].update(state='ARCHIVED_NOT_EXPORTED')
    result['collections'][new_collection]={'owner':OWNER,'state':'PREVIEW_NOT_EXPORTED',
                  'parents':['SCENE'],'children':[],'map_identity':state['map_identity']}
    for oid,signature in new_objects.items():
        result['links'][oid]=[new_collection]
        result['object_owners'][oid]=OWNER
        result['signatures'][oid]=signature
    result['preview']=new_collection
    return result


def commit(operations,verify=lambda:None):
    """operations=[(description,do,undo)]. Undo must be idempotent.

    Register rollback before attempting each operation, since a setter may
    mutate and then raise. Rollback errors are surfaced, never hidden as success.
    """
    attempted=[]
    try:
        for description,forward,backward in operations:
            attempted.append((description,backward))
            forward()
        verify()
    except Exception as exc:
        failures=[]
        for description,backward in reversed(attempted):
            try: backward()
            except Exception as rollback_error:
                failures.append(description+': '+str(rollback_error))
        if failures:
            raise PreservationError('Operation failed; rollback INCOMPLETE, preserve recovery ledger: '+str(exc)+'; '+'; '.join(failures)) from exc
        raise PreservationError('Operation failed and was rolled back: '+str(exc)) from exc