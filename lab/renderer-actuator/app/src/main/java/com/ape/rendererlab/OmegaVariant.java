package com.ape.rendererlab;

import android.content.Context;

import com.ape.rea.ReaState;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Typed OMEGA variant contract (ape.omega.variant/1).
 *
 * The asset is generated from typed Excel-matrix sources by
 * work/visual-policy/omega/contract/build_variant.py. This class accepts only a strict
 * typed document: unknown/missing fields, wrong types, out-of-range controls or a recipe
 * mismatch reject the variant before any effect is attached.
 *
 * REA-01: the spatial denoise is a bounded native-resolution approximation. It is never
 * nlmeans/hqdn3d/atadenoise equivalence, and this class does not claim it is.
 */
public final class OmegaVariant {
    public static final String SCHEMA = "ape.omega.variant/1";
    private static final String ENGINE = "rea_spatial_gles";
    private static final String SCALE_MODE = "native_texture_then_display";
    private static final String OPERATION = "spatial_denoise";
    private static final long MEMORY_BUDGET_BYTES = 64L * 1024L * 1024L;
    private static final Pattern VARIANT_ID =
            Pattern.compile("[A-Z][A-Z0-9_]*\\|P[0-5](\\.5)?\\|9\\.4\\.2\\|L[1-7]_[a-z_]+");
    private static final Pattern PROFILE = Pattern.compile("P[0-5](\\.5)?");
    private static final Pattern STAGE = Pattern.compile("L[1-7]_[a-z_]+");
    private static final Pattern SHA256 = Pattern.compile("[a-f0-9]{64}");
    private static final Set<String> TOP_KEYS = new HashSet<>(Arrays.asList(
            "schema", "variant_id", "operation", "profile", "stage", "engine", "scale_mode",
            "quality", "max_processing_height", "controls", "expected", "excel_provenance",
            "typed_params", "omega_mapping", "doctrine", "clip_policy"));

    private final String id;
    private final String profile;
    private final String stage;
    private final String engine;
    private final String scaleMode;
    private final int quality;
    private final int maxProcessingHeight;
    private final float denoise;
    private final float sharpen;
    private final float vibrance;
    private final float contrast;
    private final String sha256;

    private OmegaVariant(String id, String profile, String stage, String engine, String scaleMode,
                         int quality, int maxProcessingHeight, float denoise, float sharpen,
                         float vibrance, float contrast, String sha256) {
        this.id = id;
        this.profile = profile;
        this.stage = stage;
        this.engine = engine;
        this.scaleMode = scaleMode;
        this.quality = quality;
        this.maxProcessingHeight = maxProcessingHeight;
        this.denoise = denoise;
        this.sharpen = sharpen;
        this.vibrance = vibrance;
        this.contrast = contrast;
        this.sha256 = sha256;
    }

    public static OmegaVariant load(Context context, String assetName) throws Exception {
        if (context == null || assetName == null || assetName.isEmpty())
            throw new IllegalArgumentException("context and asset required");
        try (InputStream input = context.getAssets().open(assetName)) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int read;
            while ((read = input.read(chunk)) != -1) {
                if (buffer.size() + read > 65536) throw new IllegalArgumentException("variant asset too large");
                buffer.write(chunk, 0, read);
            }
            byte[] raw = buffer.toByteArray();
            return parse(new String(raw, StandardCharsets.UTF_8), sha256(raw));
        }
    }

    static OmegaVariant parse(String json, String sha) throws Exception {
        JSONObject root = new JSONObject(json);
        Set<String> keys = new HashSet<>();
        for (Iterator<String> it = root.keys(); it.hasNext(); ) keys.add(it.next());
        if (!keys.equals(TOP_KEYS)) throw new IllegalArgumentException("variant keys");
        if (!SCHEMA.equals(root.getString("schema"))) throw new IllegalArgumentException("variant schema");
        String id = root.getString("variant_id");
        String profile = root.getString("profile");
        String stage = root.getString("stage");
        if (!VARIANT_ID.matcher(id).matches()) throw new IllegalArgumentException("variant_id");
        if (!PROFILE.matcher(profile).matches()) throw new IllegalArgumentException("profile");
        if (!STAGE.matcher(stage).matches()) throw new IllegalArgumentException("stage");
        if (!id.contains("|" + profile + "|") || !id.endsWith("|" + stage))
            throw new IllegalArgumentException("variant_id/profile/stage mismatch");
        if (!OPERATION.equals(root.getString("operation"))) throw new IllegalArgumentException("operation");
        String engine = root.getString("engine");
        String scaleMode = root.getString("scale_mode");
        if (!ENGINE.equals(engine)) throw new IllegalArgumentException("engine");
        if (!SCALE_MODE.equals(scaleMode)) throw new IllegalArgumentException("scale_mode");
        int quality = root.getInt("quality");
        if (quality != 0) throw new IllegalArgumentException("quality");
        int maxHeight = root.getInt("max_processing_height");
        if (maxHeight < 1 || maxHeight > 1080) throw new IllegalArgumentException("max_processing_height");

        JSONObject controls = root.getJSONObject("controls");
        if (controls.length() != 4) throw new IllegalArgumentException("controls keys");
        float denoise = control(controls, "denoise");
        float sharpen = control(controls, "sharpen");
        float vibrance = control(controls, "vibrance");
        float contrast = control(controls, "contrast");

        JSONObject expected = root.getJSONObject("expected");
        int width = expected.getInt("width");
        int height = expected.getInt("height");
        if (width < 1 || width > 1920 || height < 1 || height > 1080)
            throw new IllegalArgumentException("expected raster");
        if (!"1:1".equals(expected.getString("sar"))) throw new IllegalArgumentException("expected sar");
        double fps = expected.getDouble("fps");
        if (!(fps >= 1.0 && fps <= 120.0)) throw new IllegalArgumentException("expected fps");
        if (expected.getString("source_class").isEmpty()) throw new IllegalArgumentException("source_class");
        if (!"bt709".equals(expected.getString("color_primaries"))
                || !"bt709".equals(expected.getString("color_transfer"))
                || !"bt709".equals(expected.getString("color_matrix"))
                || !"tv".equals(expected.getString("color_range")))
            throw new IllegalArgumentException("expected color");

        JSONObject provenance = root.getJSONObject("excel_provenance");
        if (!SHA256.matcher(provenance.getString("matrix_sha256")).matches())
            throw new IllegalArgumentException("matrix_sha256");
        if (!id.equals(provenance.getString("row_key"))) throw new IllegalArgumentException("provenance row");
        if (!"etapa".equals(provenance.getString("row_kind"))) throw new IllegalArgumentException("row_kind");

        JSONObject typed = root.getJSONObject("typed_params");
        double nlmeansS = typed.getDouble("nlmeans_s");
        int nlmeansP = typed.getInt("nlmeans_p");
        int nlmeansR = typed.getInt("nlmeans_r");
        int radius = typed.getInt("gradfun_radius");
        double strength = typed.getDouble("gradfun_strength");
        if (!(nlmeansS >= 0 && nlmeansS <= 100)) throw new IllegalArgumentException("nlmeans_s");
        if (nlmeansP < 1 || nlmeansP > 99) throw new IllegalArgumentException("nlmeans_p");
        if (nlmeansR < 1 || nlmeansR > 99) throw new IllegalArgumentException("nlmeans_r");
        if (radius < 1 || radius > 99) throw new IllegalArgumentException("gradfun_radius");
        if (!(strength >= 0 && strength <= 1)) throw new IllegalArgumentException("gradfun_strength");

        JSONObject mapping = root.getJSONObject("omega_mapping");
        if (!"profile_recipe".equals(mapping.getString("kind"))) throw new IllegalArgumentException("mapping kind");
        if (!profile.equals(mapping.getString("profile"))) throw new IllegalArgumentException("mapping profile");
        JSONObject expectedControls = mapping.getJSONObject("controls_expected");
        if (expectedControls.length() != 4) throw new IllegalArgumentException("mapping controls");
        if (Math.abs(expectedControls.getDouble("denoise") - denoise) > 1e-6
                || Math.abs(expectedControls.getDouble("sharpen") - sharpen) > 1e-6
                || Math.abs(expectedControls.getDouble("vibrance") - vibrance) > 1e-6
                || Math.abs(expectedControls.getDouble("contrast") - contrast) > 1e-6)
            throw new IllegalArgumentException("mapping controls drift");
        if (root.getJSONArray("doctrine").length() < 2) throw new IllegalArgumentException("doctrine");
        if (root.getString("clip_policy").isEmpty()) throw new IllegalArgumentException("clip_policy");

        return new OmegaVariant(id, profile, stage, engine, scaleMode, quality, maxHeight,
                denoise, sharpen, vibrance, contrast, sha);
    }

    private static float control(JSONObject controls, String key) throws Exception {
        double value = controls.getDouble(key);
        if (!Double.isFinite(value) || value < 0.0 || value > 1.0)
            throw new IllegalArgumentException("control " + key);
        return (float) value;
    }

    private static String sha256(byte[] raw) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        byte[] hashed = digest.digest(raw);
        StringBuilder text = new StringBuilder(hashed.length * 2);
        for (byte value : hashed) text.append(String.format("%02x", value));
        return text.toString();
    }

    /** The server command is accepted only if it carries exactly this typed recipe. */
    public boolean matches(JSONObject controls) throws Exception {
        if (controls == null) return false;
        if (!ENGINE.equals(controls.getString("engine"))) return false;
        if (!SCALE_MODE.equals(controls.getString("scale_mode"))) return false;
        if (controls.getInt("quality") != quality) return false;
        if (!near(controls.getDouble("denoise"), denoise)) return false;
        if (!near(controls.getDouble("sharpen"), sharpen)) return false;
        if (!near(controls.getDouble("vibrance"), vibrance)) return false;
        return near(controls.getDouble("contrast"), contrast);
    }

    private static boolean near(double left, float right) {
        return Double.isFinite(left) && Math.abs(left - right) <= 1e-6;
    }

    /** Apply the typed operation to a fresh candidate state; native bypass stays available. */
    public void apply(ReaState state) {
        state.quality = quality;
        state.qualityCeiling = quality;
        state.scaleLevel = 0;
        state.maxProcessingHeight = maxProcessingHeight;
        state.memoryBudgetBytes = MEMORY_BUDGET_BYTES;
        state.denoise = denoise;
        state.sharpen = sharpen;
        state.vibrance = vibrance;
        state.contrast = contrast;
    }

    public String id() { return id; }
    public String profile() { return profile; }
    public String stage() { return stage; }
    public String engine() { return engine; }
    public String scaleMode() { return scaleMode; }
    public int quality() { return quality; }
    public int maxProcessingHeight() { return maxProcessingHeight; }
    public float denoise() { return denoise; }
    public float sharpen() { return sharpen; }
    public float vibrance() { return vibrance; }
    public float contrast() { return contrast; }
    public String sha256() { return sha256; }
}
