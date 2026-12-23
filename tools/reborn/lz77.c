/* This file is part of OpenTTD. Licensed under the GNU General Public License version 2. */
/* Small LZ77 encoder for the GRF sprite format, used by grfwriter.py. */
#include <stdint.h>
#include <string.h>

#define WINDOW 2047
#define HASH_SIZE 65536

int grf_compress(const uint8_t *in, int n, uint8_t *out)
{
	static int head[HASH_SIZE];
	static int prev[1 << 24];
	int o = 0, lit = 0, i = 0;
	memset(head, 0xFF, sizeof(head));
	while (i < n) {
		int best = 0, off = 0;
		if (i + 3 <= n) {
			unsigned h = ((in[i] * 2654435761u) ^ (in[i + 1] * 40503u) ^ (in[i + 2] * 69069u)) & (HASH_SIZE - 1);
			int max = n - i < 16 ? n - i : 16;
			int tries = 48;
			for (int c = head[h]; c >= 0 && i - c <= WINDOW && tries-- > 0; c = prev[c]) {
				int l = 0;
				while (l < max && in[c + l] == in[i + l]) l++;
				if (l > best) { best = l; off = i - c; if (l == max) break; }
			}
		}
		int step = best >= 3 ? best : 1;
		if (best >= 3) {
			while (lit > 0) {
				int k = lit > 127 ? 127 : lit;
				out[o++] = k; memcpy(out + o, in + i - lit, k); o += k; lit -= k;
			}
			out[o++] = (uint8_t)((-best * 8) | (off >> 8));
			out[o++] = off & 0xFF;
		} else {
			lit++;
		}
		for (int k = 0; k < step; k++, i++) {
			if (i + 3 <= n) {
				unsigned h = ((in[i] * 2654435761u) ^ (in[i + 1] * 40503u) ^ (in[i + 2] * 69069u)) & (HASH_SIZE - 1);
				prev[i] = head[h]; head[h] = i;
			}
		}
	}
	while (lit > 0) {
		int k = lit > 127 ? 127 : lit;
		out[o++] = k; memcpy(out + o, in + n - lit, k); o += k; lit -= k;
	}
	return o;
}
