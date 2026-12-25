package io.github.raullopeslopez.fitit.session;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import io.github.raullopeslopez.fitit.MainActivity;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Abrir la app con una orden: «empieza el de hoy» («Empezar entreno» en el widget),
 * «abre Comida» (su pestaña) o «abre la revisión» (su aviso).
 *
 * <p>La orden viaja en extras del intent; {@link SessionPlugin} la lee una sola vez
 * y se la pasa a la página, que es quien sabe empezar el de hoy
 * (la regla de «continuar el de hoy» vive en Días y no se duplica aquí).
 */
public final class SessionLaunch {
    public static final String EXTRA_ACTION = "fitit_launch";
    public static final String START = "start";
    public static final String REVIEW = "review";
    public static final String FOOD = "food";

    private SessionLaunch() {}

    static Intent intent(Context context, String action) {
        return new Intent(context, MainActivity.class)
                .putExtra(EXTRA_ACTION, action)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_CLEAR_TOP
                        | Intent.FLAG_ACTIVITY_SINGLE_TOP);
    }

    static PendingIntent start(Context context) {
        return PendingIntent.getActivity(context, 31, intent(context, START),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** El aviso de la revisión semanal: la página abre Comida, donde está la tarjeta. */
    static PendingIntent review(Context context) {
        return PendingIntent.getActivity(context, 33, intent(context, REVIEW),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** La pantalla Comida del widget: la página abre Comida, como el aviso. */
    static PendingIntent food(Context context) {
        return PendingIntent.getActivity(context, 34, intent(context, FOOD),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Abrir la app sin orden: «Abrir Fitit» de «Sesión caducada», que sólo lleva a entrar. */
    static PendingIntent app(Context context) {
        Intent intent = new Intent(context, MainActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_CLEAR_TOP
                        | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(context, 32, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /**
     * La orden del intent, una sola vez: se quita al leerla, para que recrear la
     * actividad (girar el teléfono) no vuelva a empezar un entreno. Null si no hay.
     */
    public static JSONObject take(Intent intent) {
        if (intent == null) return null;
        String action = intent.getStringExtra(EXTRA_ACTION);
        if (action == null) return null;
        intent.removeExtra(EXTRA_ACTION);
        try {
            return new JSONObject().put("action", action);
        } catch (JSONException e) {
            return null;
        }
    }
}
