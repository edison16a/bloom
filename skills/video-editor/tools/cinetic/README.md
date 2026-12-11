# cinetic, for full 2D films

[cinetic](https://github.com/Leonxlnx/cinetic) by Leonxlnx (MIT licence) is a Remotion kit and a director's method for motion design films: kinetic type, a 3D camera, product UI built in code, transitions, licensed sound, and scripts that measure every frame.

This workspace uses it only for films with no real footage or product capture in them. `launch-video/references/2d.md` says when, and which of our rules still apply on top of cinetic's.

```bash
tools/cinetic/setup.sh
```

The script fetches cinetic at a pinned commit into `tools/cinetic/upstream/` (not committed here). Change `PIN` in `setup.sh` to move to a newer version, then run it with `--update`.
