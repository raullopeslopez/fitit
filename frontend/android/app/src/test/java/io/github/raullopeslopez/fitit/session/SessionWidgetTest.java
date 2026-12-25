package io.github.raullopeslopez.fitit.session;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.Manifest;
import android.app.Application;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;
import android.view.View;
import android.widget.Chronometer;
import android.widget.TextView;
import androidx.test.core.app.ApplicationProvider;
import androidx.work.testing.WorkManagerTestInitHelper;
import io.github.raullopeslopez.fitit.R;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAppWidgetManager;

// El widget 4×1 de la pantalla de inicio. Spec: DESIGN.md, «El 4×1».
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class SessionWidgetTest {
    private Context context;
    private SessionStore store;
    private ShadowAppWidgetManager widgets;
    private int widgetId;

    @Before
    public void setUp() throws Exception {
        context = ApplicationProvider.getApplicationContext();
        shadowOf((Application) context).grantPermissions(Manifest.permission.POST_NOTIFICATIONS);
        WorkManagerTestInitHelper.initializeTestWorkManager(context);
        store = new SessionStore(context, new SessionStoreTest.FakeCipher());
        Session.useForTests(store, new QueueDrainerTest.FakeHttp());
        widgets = shadowOf(AppWidgetManager.getInstance(context));
        widgetId = widgets.createWidget(SessionWidget.class, R.layout.widget_session_4x1);
    }

    @After
    public void tearDown() {
        Session.useForTests(null, null);
    }

    private View view() {
        return widgets.getViewFor(widgetId);
    }

    private String text(int id) {
        return ((TextView) view().findViewById(id)).getText().toString();
    }

    private boolean shown(int id) {
        View v = view().findViewById(id);
        return v != null && v.getVisibility() == View.VISIBLE;
    }

    /** El tiempo de más: cuenta hacia arriba desde el fin del descanso, con «+», en ámbar. */
    static void assertOvertime(Context context, Chronometer over) {
        assertFalse(over.isCountDown());
        long since = SystemClock.elapsedRealtime() - over.getBase();
        assertTrue("desde el fin: " + since, since >= 12_000 && since <= 14_000);
        assertEquals("+%s", over.getFormat());
        assertTrue(over.getText().toString(), over.getText().toString().matches("\\+00:1[234]"));
        assertEquals(context.getColor(R.color.widget_accent_ink), over.getCurrentTextColor());
    }

    /** Todo el texto que se ve en un widget pintado. */
    static java.util.List<String> texts(View root) {
        java.util.List<String> found = new java.util.ArrayList<>();
        collect(root, found);
        return found;
    }

    /** Cuántas vistas visibles se describen así a un lector de pantalla. */
    static int described(View view, String description) {
        if (view.getVisibility() != View.VISIBLE) return 0;
        int count = description.contentEquals(
                view.getContentDescription() == null ? "" : view.getContentDescription()) ? 1 : 0;
        if (view instanceof android.view.ViewGroup) {
            android.view.ViewGroup group = (android.view.ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) count += described(group.getChildAt(i), description);
        }
        return count;
    }

    private static void collect(View view, java.util.List<String> found) {
        if (view.getVisibility() != View.VISIBLE) return;
        if (view instanceof TextView) found.add(((TextView) view).getText().toString());
        if (view instanceof android.view.ViewGroup) {
            android.view.ViewGroup group = (android.view.ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) collect(group.getChildAt(i), found);
        }
    }

    @Test
    public void itSaysTheDayAndOffersToStart() {
        SessionWidget.updateAll(context);

        assertTrue(shown(R.id.widget_idle));
        assertEquals("Entreno", text(R.id.widget_idle_title));
        assertEquals("Empezar entreno", text(R.id.widget_start));
    }

    @Test
    public void startWorkoutOpensTheAppToStartTodays() {
        SessionWidget.updateAll(context);

        view().findViewById(R.id.widget_start).performClick();

        Intent started = shadowOf((Application) context).getNextStartedActivity();
        assertNotNull(started);
        assertEquals(SessionLaunch.START, started.getStringExtra(SessionLaunch.EXTRA_ACTION));
    }

    @Test
    public void theLaunchOrderIsReadOnce() {
        Intent intent = SessionLaunch.intent(context, SessionLaunch.START);

        JSONObject first = SessionLaunch.take(intent);
        assertEquals("start", first.optString("action"));
        // La app no vuelve a empezar un entreno al girar el teléfono o recrearse.
        assertEquals(null, SessionLaunch.take(intent));
    }
}
