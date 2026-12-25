package io.github.raullopeslopez.fitit.session;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * Lo que llega sin abrir la app: el fin del descanso, las pestañas del widget y el
 * cambio de día. Una acción que ya no existe (un widget pintado por una versión
 * anterior) no hace nada.
 */
public final class SessionActionReceiver extends BroadcastReceiver {
    static final String PREFIX = "io.github.raullopeslopez.fitit.session.";
    /** Una pestaña del widget; cuál, en {@link #EXTRA_TAB}. */
    static final String ACTION_TAB = PREFIX + "TAB";
    /** El nombre de la pestaña ({@link IdleSummary.Page}). */
    static final String EXTRA_TAB = "tab";
    /** Cambio de día: los widgets se repintan ({@link SessionAlarms#armDay}). */
    static final String ACTION_DAY = PREFIX + "DAY";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (RestAlarm.ACTION.equals(action)) {
            RestAlarm.ring(context);
        } else if (ACTION_TAB.equals(action)) {
            Session.store(context).setIdleTab(intent.getStringExtra(EXTRA_TAB));
            SessionWidget.updateAll(context);
        } else if (ACTION_DAY.equals(action)) {
            SessionWidget.updateAll(context);
        }
    }

    static PendingIntent broadcast(Context context, Intent intent, int code) {
        return PendingIntent.getBroadcast(context, code, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
