package io.github.raullopeslopez.fitit.session;

import android.Manifest;
import android.app.NotificationManager;
import android.content.Intent;
import android.os.Build;
import androidx.core.app.NotificationManagerCompat;
import androidx.work.WorkManager;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import java.util.List;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * El puente entre la página y la cola nativa. Lo usa {@code platform/session.js}.
 *
 * <p>La página encola, renombra y borra aquí con operaciones sueltas, nunca
 * mandando la cola entera: una foto de la cola escrita desde la página pisaría lo
 * que el nativo acaba de enviar. Tras cada cambio, y cuando un envío termina, la
 * página recibe la cola tal como la tiene el nativo, para pintar las filas «sin
 * enviar». Spec: docs/widgets-entreno.md, fase 1.
 */
@CapacitorPlugin(
        name = "FititSession",
        permissions = {
            @Permission(alias = "notifications", strings = {Manifest.permission.POST_NOTIFICATIONS})
        })
public class SessionPlugin extends Plugin {
    private final SessionEvents.Listener listener = this::onSent;

    private SessionStore store() {
        return Session.store(getContext());
    }

    @Override
    public void load() {
        SessionEvents.add(listener);
        RestAlarm.retireOldCard(getContext());
        // La app arrancó desde el widget o un aviso: la orden espera a
        // que la página se ponga a escuchar (retenida hasta entonces).
        announceLaunch(getActivity() == null ? null : getActivity().getIntent());
    }

    /** Con la app ya abierta, el mismo toque llega aquí. */
    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        announceLaunch(intent);
    }

    /** «Abre este entreno» o «empieza el de hoy», una sola vez: `launch`. */
    private void announceLaunch(Intent intent) {
        JSONObject order = SessionLaunch.take(intent);
        if (order == null) return;
        try {
            notifyListeners("launch", JSObject.fromJSONObject(order), true);
        } catch (JSONException e) {
            // Una orden ilegible se ignora: la app abre donde abriría.
        }
    }

    /** Con la app delante, el fin del descanso lo da la página. */
    @Override
    protected void handleOnResume() {
        super.handleOnResume();
        RestAlarm.watching(getContext(), true);
    }

    @Override
    protected void handleOnPause() {
        super.handleOnPause();
        RestAlarm.watching(getContext(), false);
    }

    @Override
    protected void handleOnDestroy() {
        RestAlarm.watching(getContext(), false);
        SessionEvents.remove(listener);
    }

    /** Un envío terminó: la cola que queda, lo que contestó el servidor y lo rechazado. */
    private void onSent(QueueDrainer.Outcome outcome) {
        JSObject data = withRejected(queueOnly());
        data.put("sent", outcome.sent);
        if (outcome.lastWorkout != null) {
            try {
                data.put("workout", JSObject.fromJSONObject(outcome.lastWorkout));
            } catch (JSONException e) {
                // Sin entreno la página se queda con lo que tenía; la cola ya va.
            }
        }
        notifyListeners("changed", data);
    }

    /** La cola tal como la tiene el nativo. Lo que contesta cada operación. */
    private JSObject queueOnly() {
        List<JSONObject> queue = store().queue();
        JSObject data = new JSObject();
        data.put("queue", new JSArray(queue));
        return data;
    }

    /**
     * Y las series rechazadas desde la última vez, que se cuentan una sola vez:
     * sólo lo recogen el aviso de fin de envío y {@link #snapshot(PluginCall)}.
     * Si lo recogiera cualquier operación, la respuesta a un «encolar» se comería
     * el aviso de que el servidor rechazó una serie.
     */
    private JSObject withRejected(JSObject data) {
        data.put("rejected", store().takeRejected());
        return data;
    }

    @PluginMethod
    public void enqueue(PluginCall call) {
        JSObject entry = call.getObject("entry");
        if (entry == null) {
            call.reject("entry is required");
            return;
        }
        try {
            store().enqueue(entry);
        } catch (JSONException e) {
            call.reject("malformed entry", e);
            return;
        }
        call.resolve(queueOnly());
    }

    /** La cola que la página tenía antes de que existiera ésta: se adopta, sin repetir. */
    @PluginMethod
    public void adopt(PluginCall call) {
        JSArray entries = call.getArray("entries", new JSArray());
        for (int i = 0; i < entries.length(); i++) {
            JSONObject entry = entries.optJSONObject(i);
            if (entry == null) continue;
            try {
                store().enqueue(entry);
            } catch (JSONException e) {
                // Una entrada rota no puede dejar fuera a las demás.
            }
        }
        // Lo adoptado puede estar esperando desde antes de esta versión: sale ya.
        if (!store().queue().isEmpty()) SessionSender.schedule(getContext());
        call.resolve(queueOnly());
    }

    @PluginMethod
    public void drop(PluginCall call) {
        store().drop(call.getString("tmpId", ""));
        call.resolve(queueOnly());
    }

    @PluginMethod
    public void dropFor(PluginCall call) {
        store().dropFor(call.getString("name", ""));
        call.resolve(queueOnly());
    }

    /** Un entreno borrado en la app: sus series sin enviar. */
    @PluginMethod
    public void forget(PluginCall call) {
        Integer workoutId = call.getInt("workoutId");
        if (workoutId == null) {
            call.reject("workoutId is required");
            return;
        }
        store().forgetWorkout(workoutId);
        call.resolve(queueOnly());
    }

    @PluginMethod
    public void rename(PluginCall call) {
        try {
            store().rename(call.getString("from", ""), call.getString("to", ""));
        } catch (JSONException e) {
            call.reject("rename failed", e);
            return;
        }
        call.resolve(queueOnly());
    }

    @PluginMethod
    public void snapshot(PluginCall call) {
        call.resolve(withRejected(queueOnly()));
    }

    /** Vaciar la cola en cuanto haya red; el resultado llega como evento «changed». */
    @PluginMethod
    public void flush(PluginCall call) {
        SessionSender.schedule(getContext());
        call.resolve();
    }

    @PluginMethod
    public void setSession(PluginCall call) {
        String token = call.getString("token");
        String apiBase = call.getString("apiBase");
        if (token == null || apiBase == null) {
            call.reject("token and apiBase are required");
            return;
        }
        // Un token nuevo es justo lo que esperaba una cola parada por un 401, y
        // lo que quita «Sesión caducada» de los widgets.
        store().setSession(token, apiBase, call.getString("clientVersion"));
        SessionWidget.updateAll(getContext());
        SessionSender.schedule(getContext());
        // El aviso de la revisión semanal ya no existe, pero WorkManager guarda lo
        // que programó una APK anterior: hay que cancelarlo, y quitar su canal.
        WorkManager.getInstance(getContext()).cancelUniqueWork("fitit_review");
        getContext().getSystemService(NotificationManager.class)
                .deleteNotificationChannel("fitit_review");
        call.resolve();
    }

    /** Cerrar sesión: el token se va, y lo que enseñaban los widgets con él. */
    @PluginMethod
    public void clearToken(PluginCall call) {
        store().clearToken();
        RestAlarm.clear(getContext());
        SessionWidget.updateAll(getContext());
        call.resolve();
    }

    // --- El descanso --------------------------------------------------------

    /** «Descanso terminado» a la hora {@code at} (epoch ms). Otra llamada la mueve. */
    @PluginMethod
    public void restAlarm(PluginCall call) {
        Long at = call.getLong("at");
        if (at == null) {
            call.reject("at is required");
            return;
        }
        RestAlarm.arm(getContext(), at);
        call.resolve();
    }

    /** Saltado, deshecho o terminado: ni alarma ni aviso. */
    @PluginMethod
    public void clearRestAlarm(PluginCall call) {
        RestAlarm.clear(getContext());
        call.resolve();
    }

    /**
     * Lo que enseña el widget (último entreno, pasos de hoy, objetivo),
     * en piezas que se juntan con lo que ya había. Ver widgetSummary.js.
     */
    @PluginMethod
    public void summary(PluginCall call) {
        JSObject summary = call.getObject("summary");
        if (summary == null) {
            call.reject("summary is required");
            return;
        }
        store().mergeSummary(summary);
        SessionWidget.updateAll(getContext());
        call.resolve();
    }

    /**
     * El permiso de notificaciones, que Android 13+ pide una vez. Hasta 12 no es un
     * permiso que se pida: se contesta con si las notificaciones están activadas.
     */
    @PluginMethod
    public void ensureNotifications(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU
                || getPermissionState("notifications") == PermissionState.GRANTED) {
            answerNotifications(call);
            return;
        }
        requestPermissionForAlias("notifications", call, "notificationsAnswered");
    }

    @PermissionCallback
    private void notificationsAnswered(PluginCall call) {
        answerNotifications(call);
    }

    private void answerNotifications(PluginCall call) {
        JSObject answer = new JSObject();
        answer.put("granted", NotificationManagerCompat.from(getContext()).areNotificationsEnabled());
        call.resolve(answer);
    }
}
