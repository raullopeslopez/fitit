package io.github.raullopeslopez.fitit.session;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;
import io.github.raullopeslopez.fitit.R;

/**
 * «Descanso terminado»: el único aviso del entreno (#519). Mientras descansas no
 * hay nada en la bandeja; llega a la hora de fin, vibra, no tiene botones y se va
 * solo. Con la app delante no sale: la página ya vibra y quita su reloj.
 *
 * <p>La alarma es <b>exacta</b> ({@code USE_EXACT_ALARM}): la inexacta, con el
 * teléfono bloqueado, llegaba más de un minuto tarde (0.13.1). Si Android no la
 * deja, vuelve a la inexacta. Spec: docs/widgets-entreno.md, «El aviso».
 */
final class RestAlarm {
    static final String ACTION = SessionActionReceiver.PREFIX + "REST_ALARM";
    static final String CHANNEL = "fitit_descanso";
    static final int ID = 4103;
    /** Pasado un minuto ya no dice nada útil. */
    static final long STAYS_MS = 60_000;
    /** Tres toques medianos: los largos no llegaban enteros en el Xiaomi (0.18.0). */
    static final long[] PATTERN = {0, 200, 150, 200, 150, 200};

    // La tarjeta fija de antes de la 0.54.0 y todos los canales que tuvo: Android
    // los conserva en Ajustes aunque el código se haya ido.
    private static final int OLD_CARD = 4102;
    private static final String[] RETIRED = {
        "fitit-sesion", "fitit-fin-descanso", "fitit_session", "fitit_fin_descanso",
        "fitit_entreno_fin", "fitit_entreno_cuenta", "fitit_entreno_crece",
        "fitit_entreno_toques", "fitit_entreno"};

    /** ¿Está la app delante? Lo dice {@link SessionPlugin}; sin proceso, no. */
    private static volatile boolean watched;

    private RestAlarm() {}

    /** El descanso acaba en {@code at}. Otra llamada mueve la hora. */
    static void arm(Context context, long at) {
        NotificationManagerCompat.from(context).cancel(ID);
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        // Antes de Android 12 no hace falta permiso; desde ahí, el del manifiesto.
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarms.canScheduleExactAlarms()) {
            try {
                alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, intent(context));
                return;
            } catch (SecurityException e) {
                // Permiso retirado entre la pregunta y la alarma: la inexacta.
            }
        }
        alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, intent(context));
    }

    /** Saltado, deshecho o terminado en la app: ni alarma ni aviso. */
    static void clear(Context context) {
        context.getSystemService(AlarmManager.class).cancel(intent(context));
        NotificationManagerCompat.from(context).cancel(ID);
    }

    /** La app pasa delante o se va. Al volver a ella, el aviso sobra. */
    static void watching(Context context, boolean now) {
        watched = now;
        if (now) NotificationManagerCompat.from(context).cancel(ID);
    }

    static void ring(Context context) {
        if (watched) return;
        NotificationManagerCompat manager = NotificationManagerCompat.from(context);
        // Sin permiso (Android 13+) no hay aviso; el reloj de la app sigue.
        if (!manager.areNotificationsEnabled()) return;
        channel(context);
        try {
            manager.notify(ID, new NotificationCompat.Builder(context, CHANNEL)
                    .setSmallIcon(R.drawable.ic_stat_fitit)
                    .setContentTitle(context.getString(R.string.rest_over))
                    .setContentIntent(SessionLaunch.app(context))
                    .setCategory(NotificationCompat.CATEGORY_ALARM)
                    .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
                    .setAutoCancel(true)
                    .setTimeoutAfter(STAYS_MS)
                    .build());
        } catch (SecurityException e) {
            // Permiso retirado entre la comprobación y el aviso: igual que sin él.
        }
    }

    /** Al actualizar desde una versión con tarjeta fija: fuera ella y sus canales. */
    static void retireOldCard(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.cancel(OLD_CARD);
        for (String id : RETIRED) manager.deleteNotificationChannel(id);
    }

    private static void channel(Context context) {
        // Alta: que se asome aunque estés en otra app, que es cuando hace falta.
        NotificationChannel channel = new NotificationChannel(
                CHANNEL, context.getString(R.string.rest_over), NotificationManager.IMPORTANCE_HIGH);
        channel.setSound(null, null);
        channel.enableVibration(true);
        channel.setVibrationPattern(PATTERN);
        channel.setShowBadge(false);
        channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        context.getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    private static PendingIntent intent(Context context) {
        return SessionActionReceiver.broadcast(
                context, new Intent(context, SessionActionReceiver.class).setAction(ACTION), 16);
    }
}
