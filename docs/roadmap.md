# Lash Studio roadmap

## Current baseline

The homepage links to the public catalog. The HTML and JSON catalogs share an active-style query. Staff can create styles with an admin token. The booking buttons connect to the studio’s external booking page once its URL is configured.

## Suggested build order

| Milestone | Scope | Done when |
| --- | --- | --- |
| Studio content and booking | Confirm brand assets, real style names and descriptions, and the studio’s booking URL. | A visitor can browse real styles and reach the correct booking service from either page. |
| Staff catalog management | Confirm who manages styles, then add a staff interface for creating, editing, and publishing them. Choose a staff sign-in method before exposing the interface. | Staff can update and deactivate a style, and public pages reflect the change. |
| Launch setup | Select hosting, configure a production WSGI server and a separate database, and set environment values. | The deployed app serves its public pages over HTTPS, and the catalog and booking paths pass a smoke test. |

If the studio wants to take bookings directly in this app, define services, duration, availability, cancellations, and confirmation behavior before designing that workflow. External booking can cover the initial release.
