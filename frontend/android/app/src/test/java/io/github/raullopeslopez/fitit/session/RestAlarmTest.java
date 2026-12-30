package io.github.raullopeslopez.fitit.session;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.Manifest;
import android.app.AlarmManager;
import android.app.Application;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import androidx.test.core.app.ApplicationProvider;
import io.github.raullopeslopez.fitit.MainActivity;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlarmManager;

// El único aviso del entreno: «Descanso terminado», a su hora, y sólo si no estás
// mirando la app. Spec: docs/widgets-entreno.md, «El aviso».
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class RestAlarmTest {
    private static final long AT = 1_790_000_090_000L;

    private Context context;
    private NotificationManager notifications;
    private ShadowAlarmManager alarms;

    @Before
    public void setUp() {
        context = ApplicationProvider.getApplicationContext();
        shadowOf((Application) context).grantPermissions(Manifest.permission.POST_NOTIFICATIONS);
        notifications = context.getSystemService(NotificationManager.class);
        alarms = shadowOf(context.getSystemService(AlarmManager.class));
        RestAlarm.watching(context, false);
    }

    @After
    public void tearDown() {
        RestAlarm.watching(context, false);
    }

    private Notification shown() {
        return shadowOf(notifications).getNotification(RestAlarm.ID);
    }

    /** La hora llega: Android despierta al receptor. */
    private void ring() {
        Intent intent = new Intent(context, SessionActionReceiver.class).setAction(RestAlarm.ACTION);
        new SessionActionReceiver().onReceive(context, intent);
    }

    @Test
    public void itIsOneExactAlarmAtTheEndOfTheRest() {
        ShadowAlarmManager.setCanScheduleExactAlarms(true);
        RestAlarm.arm(context, AT);

        assertEquals(1, alarms.getScheduledAlarms().size());
        ShadowAlarmManager.ScheduledAlarm alarm = alarms.getScheduledAlarms().get(0);
        assertEquals(AT, alarm.getTriggerAtMs());
        assertTrue(alarm.isAllowWhileIdle());
        assertNull("mientras descansas no hay nada en la bandeja", shown());
    }

    @Test
    public void anotherRestMovesTheHourInsteadOfAddingOne() {
        RestAlarm.arm(context, AT);
        RestAlarm.arm(context, AT + 15_000);

        assertEquals(1, alarms.getScheduledAlarms().size());
        assertEquals(AT + 15_000, alarms.getScheduledAlarms().get(0).getTriggerAtMs());
    }

    @Test
    public void withoutExactAlarmsItStillArrivesLate() {
        ShadowAlarmManager.setCanScheduleExactAlarms(false);
        RestAlarm.arm(context, AT);
        assertEquals(1, alarms.getScheduledAlarms().size());
    }

    @Test
    public void itSaysTheRestIsOverWithNoButtonsAndGoesAwayByItself() {
        ring();

        Notification card = shown();
        assertNotNull(card);
        assertEquals("Descanso terminado", card.extras.getCharSequence(Notification.EXTRA_TITLE).toString());
        assertNull(card.actions);
        assertEquals(0, card.flags & Notification.FLAG_ONGOING_EVENT);
        assertTrue((card.flags & Notification.FLAG_AUTO_CANCEL) != 0);
        assertEquals(RestAlarm.STAYS_MS, card.getTimeoutAfter());
        Intent opens = shadowOf(card.contentIntent).getSavedIntent();
        assertEquals(MainActivity.class.getName(), opens.getComponent().getClassName());
    }

    @Test
    public void itVibratesWithoutSoundAndShowsOnTheLockScreen() {
        ring();

        NotificationChannel channel = notifications.getNotificationChannel(RestAlarm.CHANNEL);
        assertEquals("Descanso terminado", channel.getName().toString());
        assertNull(channel.getSound());
        assertTrue(channel.shouldVibrate());
        assertArrayEquals(RestAlarm.PATTERN, channel.getVibrationPattern());
        assertEquals(Notification.VISIBILITY_PUBLIC, channel.getLockscreenVisibility());
    }

    @Test
    public void lookingAtTheAppThereIsNoNotice() {
        // La página vibra y quita su reloj; el aviso diría lo mismo dos veces.
        RestAlarm.watching(context, true);
        ring();
        assertNull(shown());
    }

    @Test
    public void comingBackToTheAppTakesItAway() {
        ring();
        RestAlarm.watching(context, true);
        assertNull(shown());
    }

    @Test
    public void skippingTheRestCancelsIt() {
        RestAlarm.arm(context, AT);
        RestAlarm.clear(context);
        assertTrue(alarms.getScheduledAlarms().isEmpty());
    }

    @Test
    public void withoutPermissionNothingIsShownAndNothingBreaks() {
        shadowOf(notifications).setNotificationsEnabled(false);
        ring();
        assertNull(shown());
    }

    @Test
    public void theOldOngoingCardAndItsChannelsAreRetired() {
        for (String id : new String[] {"fitit_entreno", "fitit_entreno_toques", "fitit_session"}) {
            notifications.createNotificationChannel(
                    new NotificationChannel(id, id, NotificationManager.IMPORTANCE_DEFAULT));
        }
        notifications.notify(4102, new Notification.Builder(context, "fitit_entreno")
                .setSmallIcon(android.R.drawable.ic_dialog_info).build());

        new WidgetRefreshReceiver().onReceive(context, new Intent(Intent.ACTION_MY_PACKAGE_REPLACED));

        assertNull(shadowOf(notifications).getNotification(4102));
        assertNull(notifications.getNotificationChannel("fitit_entreno"));
        assertNull(notifications.getNotificationChannel("fitit_entreno_toques"));
        assertNull(notifications.getNotificationChannel("fitit_session"));
    }

    @Test
    public void aTapOnAnOldWidgetDoesNothing() {
        Intent old = new Intent(context, SessionActionReceiver.class)
                .setAction("io.github.raullopeslopez.fitit.session.WIDGET_REPEAT");
        new SessionActionReceiver().onReceive(context, old);
        assertNull(shown());
    }
}
