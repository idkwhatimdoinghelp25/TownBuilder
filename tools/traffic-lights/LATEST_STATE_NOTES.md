# Traffic Light Tool — Latest state notes

As of 2026-12-18; included version **0.1.0**. Sidebar: **Traffic Lights**.

**Status:** Static traffic-light set placement; PC-validation candidate, not a working signal system.

## Purpose

Creates generic pole/head/three-lens assemblies for supported mapped road approaches, with labelled inferred incoming-arm sets where supported.

## Latest recorded changes

- Separate editable set roots, coordinate-driven whole-map acquisition and explicit preview/export approval.
- Complete source acquisition is required; unavailable data is distinguished from complete empty evidence.
- Mapped approach evidence can suppress an inferred set on the same connected approach.

## Install and use

- N → Traffic Lights → BUILD WHOLE MAP — TRAFFIC LIGHT SETS.
- Inspect each supported approach's ground contact, facing and road/building clearance; compare against legacy Streetside lights.
- Move/rotate entire TL_SET roots if needed, keeping roots upright and scale 1. Review, then approve for the original AC exporter.

## Known issues and limits

- No switching phases, emission setup, turn-arrow programming, CSP configuration, AI compliance or traffic simulation. CSP is not needed for static placement.
- Generic appearance is not a count/position survey of real poles, heads or Australian-standard assets.
- Off-way, pedestrian-only, restricted, bridge/tunnel, roundabout and ambiguous evidence can be skipped rather than snapped to a guessed road.

## Validation evidence

Historical record: 91 synthetic/mocked/API-double and source-planner replay tests passed. No actual Blender mesh fitting or FBX/ksEditor/KN5/game run is established.

## Distribution and provenance

Install `04_Traffic_Light_Tool_0.1.0.zip` directly; do not extract the inner ZIP. Only the outer master ZIP needs extraction.

Source record: `ashleyoddi847-ydcwm/assetto-corsa-tools/townbuilder-traffic-lights-validation:v0`. Original Python source is unchanged; this distribution adds latest-state documentation and removes only the diagnostic snapshot files listed in the root manifest. Installer ZIP hashes therefore differ from historical originals.

Historical instructions/validation inside the add-on are source records, not evidence of new testing. Current filenames, status and limits above take precedence over older release wording. No new Blender/Windows/ksEditor/Assetto Corsa runtime test is claimed.
