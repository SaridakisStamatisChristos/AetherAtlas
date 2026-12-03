# A0 source inspection

Observed pinned archive files (read-only):

| Source commit | Path | Blob | Disposition |
|---|---|---|---|
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/core/docuframe/maps.py | f208a17180eb98d6a368eeefac2ffd9517a0dd02 | rejected: exterior-only rings, mutable download, vertex-only clipping, name keys |
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/core/docuframe/render.py | 64efb394bab37e6bf6a1e763e85a2b759cc32018 | reference only: raw frame pipe, chunking, process cleanup |
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/skills/docuframe/styles/vintage-atlas/style.json | ad05b241c6be70f69f59dce9438842625fe1d253 | adapt palette tokens in native renderer |
| d0d690c38562ec500b6b7f0eadf406c25ad0db8d | source/skills/cinematic-film/scripts/make_map.py | 37018d6be0ac7f8c3e20e3c5f384fc51ad851775 | reference only: camera plates; reject flattened rings, filename cache, reversed coordinate convention |

Source URLs: https://github.com/SaridakisStamatisChristos/Aethercreativefactory/tree/aa37cd94abebb95d02109b6d1c94250d90566dc9/source and https://github.com/SaridakisStamatisChristos/Aethercreativefactory/tree/d0d690c38562ec500b6b7f0eadf406c25ad0db8d/source. Both LICENSE files were read; notices preserved. No upstream scripts executed, no upstream runtime dependency. Native geometry uses GEOS/PROJ; render plan uses Skia. Local environment lacks Skia and direct GitHub/PyPI networking; A0 wheel/isolated render gate is OPEN, not certified. No third-party font or map asset copied here.
