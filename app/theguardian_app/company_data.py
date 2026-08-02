"""A curated set of real, permissively-licensed public company data the
Activity page lets a visitor pick from and run through the actual scanner and
policy engine. Every excerpt below is real and verbatim, fetched directly
from raw.githubusercontent.com, with its license verified by fetching the
repo's actual LICENSE file (not assumed from the repo's general reputation).

Deliberately a curated dropdown rather than a free-text URL field: fetching
whatever a visitor types would be a server-side-request-forgery footgun and
would make the demo depend on live internet access and an arbitrary
company's uptime. A fixed, pre-verified list gives the same "pick a real
company" experience without either problem.
"""

from __future__ import annotations

COMPANIES: dict[str, dict[str, str]] = {
    "Microsoft (vscode)": {
        "repo": "microsoft/vscode",
        "file": "README.md",
        "license": "MIT",
        "url": "https://github.com/microsoft/vscode/blob/main/README.md",
        "text": (
            'This repository ("Code - OSS") is where we (Microsoft) develop the Visual '
            "Studio Code product together with the community. Not only do we work on code "
            "and issues here, but we also publish our roadmap, monthly iteration plans, and "
            "our endgame plans. This source code is available to everyone under the "
            "standard MIT license."
        ),
    },
    "Stripe (stripe-python)": {
        "repo": "stripe/stripe-python",
        "file": "README.md",
        "license": "MIT",
        "url": "https://github.com/stripe/stripe-python/blob/master/README.md",
        "text": (
            "The Stripe Python library provides convenient access to the Stripe API from "
            "applications written in the Python language. It includes a pre-defined set of "
            "classes for API resources that initialize themselves dynamically from API "
            "responses which makes it compatible with a wide range of versions of the "
            "Stripe API."
        ),
    },
    "Meta (react)": {
        "repo": "facebook/react",
        "file": "CHANGELOG.md",
        "license": "MIT",
        "url": "https://github.com/facebook/react/blob/main/CHANGELOG.md",
        "text": (
            "React Server Components: Fixed missing FormData entries in Server Actions "
            "which regressed in a prior release. Type hardening and performance "
            "improvements. Added more cycle protections and extra loop protection to React "
            "Server Functions."
        ),
    },
    "Google (material-design-icons)": {
        "repo": "google/material-design-icons",
        "file": "README.md",
        "license": "Apache-2.0",
        "url": "https://github.com/google/material-design-icons/blob/master/README.md",
        "text": (
            "These are two different official icon sets from Google, using the same "
            "underlying designs. Material Symbols is the current set, introduced in April "
            "2022, built on variable font technology. Material Icons is the classic set, "
            "but no longer updated. The icons are designed under the material design "
            "guidelines."
        ),
    },
    "Spotify (backstage)": {
        "repo": "spotify/backstage",
        "file": "README.md",
        "license": "Apache-2.0",
        "url": "https://github.com/spotify/backstage/blob/master/README.md",
        "text": (
            "Backstage is an open source framework for building developer portals. Powered "
            "by a centralized software catalog, Backstage restores order to your "
            "microservices and infrastructure and enables your product teams to ship "
            "high-quality code quickly without compromising autonomy. Backstage was "
            "created by Spotify but is now hosted by the Cloud Native Computing Foundation."
        ),
    },
    "Airbnb (JavaScript style guide)": {
        "repo": "airbnb/javascript",
        "file": "README.md",
        "license": "MIT",
        "url": "https://github.com/airbnb/javascript/blob/master/README.md",
        "text": (
            "A mostly reasonable approach to JavaScript. This guide assumes you are using "
            "Babel, and requires that you use babel-preset-airbnb or the equivalent. It "
            "also assumes you are installing shims and polyfills in your app, with "
            "airbnb-browser-shims or the equivalent."
        ),
    },
    "Shopify (polaris)": {
        "repo": "Shopify/polaris",
        "file": "README.md",
        "license": "MIT",
        "url": "https://github.com/Shopify/polaris/blob/main/README.md",
        "text": (
            "The Shopify Polaris React library is deprecated. We are no longer accepting "
            "contributions or feature requests in this repository. We encourage Shopify "
            "App developers to adopt Polaris Web Components for new development, which "
            "provide a more technology-agnostic foundation."
        ),
    },
}
