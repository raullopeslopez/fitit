package io.github.raullopeslopez.fitit.session;

import android.app.AlarmManager;
import android.content.Context;
import android.content.Intent;
import java.time.ZoneId;

/** La hora a la que los widgets se repintan solos. La del descanso es {@link RestAlarm}. */
final class SessionAlarms {
    private SessionAlarms() {}

    /**
     * Repintar los widgets al cambiar de día, para lo que depende de él (IdleSummary).
     * Sin despertar al teléfono: si duerme, lo verá quien lo desbloquee, y es
     * entonces cuando repinta.
     */
    static void armDay(Context context, long now) {
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        if (alarms == null) return;
        alarms.set(AlarmManager.RTC, nextDayEdge(now, ZoneId.systemDefault()),
                SessionActionReceiver.broadcast(context, new Intent(context, SessionActionReceiver.class)
                        .setAction(SessionActionReceiver.ACTION_DAY), 12));
    }

    /**
     * El próximo cambio de día que el widget tiene que ver: las 04:00, cuando
     * empieza el día de comida, o medianoche, cuando cambian los pasos y «hace 2
     * días». La alarma vuelve a armarse al repintar, así que basta con la próxima.
     */
    static long nextDayEdge(long now, ZoneId zone) {
        java.time.ZonedDateTime at = java.time.Instant.ofEpochMilli(now).atZone(zone);
        java.time.ZonedDateTime four = at.toLocalDate().atTime(4, 0).atZone(zone);
        if (at.isBefore(four)) return four.toInstant().toEpochMilli();
        return at.toLocalDate().plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli();
    }
}
