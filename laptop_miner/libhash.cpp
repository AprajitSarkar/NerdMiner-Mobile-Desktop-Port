#include <stdint.h>
#include <string.h>
#include <math.h>

#ifndef IRAM_ATTR
#define IRAM_ATTR
#endif
#include "src/ShaTests/nerdSHA256plus.h"

extern "C" {

    double diff_from_hash(const uint8_t* hash) {
        // Find highest non-zero byte (Bitcoin hashes are Little Endian, so MSB is at index 31)
        int i = 31;
        while(i >= 0 && hash[i] == 0) i--;
        if (i < 0) return 999999999.0;
        
        // Take top 4 bytes starting from i
        double val = 0;
        val += hash[i] * pow(256.0, 3);
        if (i >= 1) val += hash[i-1] * pow(256.0, 2);
        if (i >= 2) val += hash[i-2] * pow(256.0, 1);
        if (i >= 3) val += hash[i-3] * pow(256.0, 0);
        
        // Difficulty 1 Target = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
        // Which is exactly 65535 * 256^26
        double target1 = 65535.0 * pow(256.0, 26);
        double hash_val = val * pow(256.0, i - 3);
        
        return target1 / hash_val;
    }

    // Exported function for Python
    // Returns the best nonce found and writes the best difficulty to out_best_diff
    uint32_t mine_chunk(uint8_t* header, uint32_t start_nonce, uint32_t chunk_size, double* out_best_diff) {
        uint32_t best_nonce = start_nonce;
        double best_diff = 0.0;
        uint8_t hash[32];

        // Precompute midstate and bake for the header (first 64 bytes)
        uint32_t diget_mid[8];
        nerd_mids(diget_mid, header);
        
        uint32_t bake[15];
        nerd_sha256_bake(diget_mid, header + 64, bake);

        for(uint32_t i = 0; i < chunk_size; i++) {
            uint32_t current_nonce = start_nonce + i;
            
            // Insert nonce into header (little endian, offset 76)
            ((uint32_t*)(header + 76))[0] = current_nonce;

            // Use the highly optimized baked double SHA-256
            if (nerd_sha256d_baked(diget_mid, header + 64, bake, hash)) {
                double diff = diff_from_hash(hash);
                if (diff > best_diff) {
                    best_diff = diff;
                    best_nonce = current_nonce;
                }
            }
        }
        
        *out_best_diff = best_diff;
        return best_nonce;
    }
}
