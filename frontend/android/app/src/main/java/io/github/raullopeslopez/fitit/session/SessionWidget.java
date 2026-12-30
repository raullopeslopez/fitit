package io.github.raullopeslopez.fitit.session;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.view.View;
import android.widget.RemoteViews;
import io.github.raullopeslopez.fitit.R;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/**
 * El widget 4×1 de la pantalla de inicio: el día y «Empezar entreno», que abre la
 * app en el de hoy. No controla nada del entreno (#519): eso se hace en el
 * marcador. Colores por tema del sistema (values / values-night).
 */
public class SessionWidget extends AppWidgetProvider {
    private static final DateTimeFormatter DAY =
            DateTimeFormatter.ofPattern("EEEE d", new Locale("es", "ES"));

    @Override
    public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        render(context, manager, ids);
    }

    /** Repinta todos los widgets puestos, 4×1, 4×2 y 3×2; si no hay ninguno no hace nada. */
    public static void updateAll(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        if (manager == null) return;
        int[] ids = manager.getAppWidgetIds(new ComponentName(context, SessionWidget.class));
        if (ids != null && ids.length > 0) render(context, manager, ids);
        int[] large = manager.getAppWidgetIds(new ComponentName(context, SessionWidget4x2.class));
        if (large != null && large.length > 0) {
            SessionWidget4x2.render(context, manager, large);
        }
        int[] mid = manager.getAppWidgetIds(new ComponentName(context, SessionWidget3x2.class));
        if (mid != null && mid.length > 0) {
            SessionWidget4x2.render(context, manager, mid);
        }
        if ((ids != null && ids.length > 0) || (large != null && large.length > 0)
                || (mid != null && mid.length > 0)) {
            SessionAlarms.armDay(context, System.currentTimeMillis());
        }
    }

    private static void render(Context context, AppWidgetManager manager, int[] ids) {
        RemoteViews views = views(context);
        for (int id : ids) manager.updateAppWidget(id, views);
    }

    static RemoteViews views(Context context) {
        RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.widget_session_4x1);
        return Session.store(context).sessionExpired() ? expired(context, views) : idle(context, views);
    }

    /**
     * «Sesión caducada»: el servidor rechazó el token, y hay series que no salen
     * hasta que vuelvas a entrar. Un botón con borde y sin relleno, «Abrir Fitit»
     * («Abrir» en el 4×1), que sólo abre la app. Las series siguen en la cola.
     */
    static RemoteViews expired(Context context, RemoteViews views) {
        views.setViewVisibility(R.id.widget_idle, View.GONE);
        views.setViewVisibility(R.id.widget_expired, View.VISIBLE);
        views.setOnClickPendingIntent(R.id.widget_reopen, SessionLaunch.app(context));
        views.setOnClickPendingIntent(R.id.widget_expired, SessionLaunch.app(context));
        return views;
    }

    /** «Entreno», el día, y «Empezar entreno». */
    static RemoteViews idle(Context context, RemoteViews views) {
        views.setViewVisibility(R.id.widget_expired, View.GONE);
        views.setViewVisibility(R.id.widget_idle, View.VISIBLE);
        views.setTextViewText(R.id.widget_idle_date, LocalDate.now().format(DAY));
        views.setOnClickPendingIntent(R.id.widget_start, SessionLaunch.start(context));
        views.setOnClickPendingIntent(R.id.widget_idle, SessionLaunch.start(context));
        return views;
    }
}
