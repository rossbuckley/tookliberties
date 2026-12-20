# Unasked 0.4.0

Changed Python expressions can now show an input that produces two different results. For example, changing `cost * 1.2` to `cost / 0.8` changes the result at 100 from 120 to 125.

- The scanner compares a bounded set of operations on synthetic inputs. It never imports the project or executes its functions. A sample demonstrates a possible difference in isolation. Confirm that the input and assumptions apply.
- Examples cover isolated Python edits with one input, including calculations, thresholds, rounding, filtering and ordering. Multi-line changes, custom functions and most other semantics remain outside this check.
- The JSON finding includes `previous` and `example`. Examples are advisory at the hard threshold. They can stop a gate configured for costly or easy findings. Their IDs include both sides.
- Routine hooks use one Git lookup for repository locations and compile many patterns on demand.
- The two-week trial guide includes an anonymous reporting template. No telemetry is added.

When upgrading from 0.3.4 or earlier, review reopened decisions before approving them again. Download both release assets to one directory and run `shasum -a 256 -c SHA256SUMS` before making the file executable. Check `./unasked --version` and reinstall pinned hooks to update their scanner. Keep your normal tests and review process.
