package com.ape.rea.partner;

import android.content.Context;
import androidx.media3.common.Effect;
import androidx.media3.common.util.UnstableApi;
import com.ape.rea.ReaAdaptiveEffect;
import com.ape.rea.ReaState;
import java.util.Collections;
import java.util.List;

/** Host-owned spatial pilot only, never a plugin loader or cross-app actuator.
 * Use inside a cooperating player with Media3 1.3.1, before prepare.
 * A new admission and fresh effect state are required when source or policy changes.
 * Geometry, GPU completion and actual presentation must be independently measured.
 */
@UnstableApi
public final class ApeSpatialHostAdapter {
    private ApeSpatialHostAdapter() {}

    public static List<Effect> create(Context context, ReaState state,
            boolean developerIntegrated, boolean processingPermitted,
            boolean compatibleRenderer, HostAdmission.Source source, boolean upscale) {
        if (!HostAdmission.allows(developerIntegrated,processingPermitted,compatibleRenderer,source))
            return Collections.emptyList();
        if (context == null || state == null) throw new IllegalArgumentException("host context/state");
        return Collections.<Effect>singletonList(new ReaAdaptiveEffect(context,state,upscale));
    }
}
