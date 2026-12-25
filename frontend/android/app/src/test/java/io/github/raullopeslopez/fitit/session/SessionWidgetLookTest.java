package io.github.raullopeslopez.fitit.session;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.Manifest;
import android.app.Application;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.graphics.Paint;
import android.graphics.Rect;
import android.os.Bundle;
import android.view.View;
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
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowAppWidgetManager;

// Cómo se ve: el layout inflado de verdad, medido al tamaño del Xiaomi del
// usuario. Las medidas son las de DESIGN.md, «Fuera de la app»; con
// FITIT_RENDER_DIR, además, un PNG por estado para compararlo con las vistas
// previas aprobadas.
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class SessionWidgetLookTest {
    // El fondo de pantalla de las vistas previas, para que el PNG se compare igual.
    private static final int WALL_LIGHT = 0xFFD9D4CA;
    private static final int WALL_DARK = 0xFF1D2024;

    private Context context;
    private SessionStore store;
    private ShadowAppWidgetManager widgets;

    @Before
    public void setUp() throws Exception {
        context = ApplicationProvider.getApplicationContext();
        shadowOf((Application) context).grantPermissions(Manifest.permission.POST_NOTIFICATIONS);
        WorkManagerTestInitHelper.initializeTestWorkManager(context);
        store = new SessionStore(context, new SessionStoreTest.FakeCipher());
        Session.useForTests(store, new QueueDrainerTest.FakeHttp());
        widgets = shadowOf(AppWidgetManager.getInstance(context));
    }

    @After
    public void tearDown() {
        Session.useForTests(null, null);
    }

    /** El 4×2 de 358 × 200 dp, como lo da el launcher. */
    private View large() {
        return placed(SessionWidget4x2.class, 358, 200);
    }

    /** El 3×2 del Xiaomi del usuario: ≈253 × 176 dp, medido en su captura del 2026-09-27. */
    private View xiaomi() {
        return placed(SessionWidget3x2.class, 253, 176);
    }

    /**
     * El widget al tamaño que le da el launcher, que se lo dice en sus opciones
     * (en vertical, ancho mínimo × alto máximo).
     */
    private View placed(Class<? extends SessionWidget4x2> type, float width, float height) {
        int id = widgets.createWidget(type, R.layout.widget_session_4x2);
        Bundle options = new Bundle();
        options.putInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, Math.round(width));
        options.putInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, Math.round(height));
        AppWidgetManager.getInstance(context).updateAppWidgetOptions(id, options);
        SessionWidget.updateAll(context);
        return WidgetRender.lay(context, widgets.getViewFor(id), width, height);
    }

    private View placed(float width, float height) {
        return placed(SessionWidget3x2.class, width, height);
    }

    private View fourByOne() {
        int id = widgets.createWidget(SessionWidget.class, R.layout.widget_session_4x1);
        SessionWidget.updateAll(context);
        return WidgetRender.lay(context, widgets.getViewFor(id), 358, 84);
    }

    private static boolean shown(View root, int id) {
        View v = root.findViewById(id);
        return v != null && v.getVisibility() == View.VISIBLE;
    }

    private static boolean cut(View root, int id) {
        TextView text = root.findViewById(id);
        return text.getLayout() != null && text.getLayout().getEllipsisCount(0) > 0;
    }

    private Rect at(View root, int id) {
        return WidgetRender.bounds(root, root.findViewById(id));
    }

    private float dp(int px) {
        return WidgetRender.dp(context, px);
    }

    private float sp(View root, int id) {
        return ((TextView) root.findViewById(id)).getTextSize()
                / context.getResources().getDisplayMetrics().scaledDensity;
    }

    private static void near(String what, float expected, float actual) {
        assertEquals(what, expected, actual, 1f);
    }

    /**
     * La caja del tiempo cabe entera la línea de la fuente. Con la caja del
     * tamaño del texto (30 dp para 30sp), Geist Mono, que mide 1,3 em, se
     * alineaba arriba y perdía el pie redondo del 0 y del 3.
     */
    private static void uncut(View root, int id) {
        TextView text = root.findViewById(id);
        Paint.FontMetricsInt font = text.getPaint().getFontMetricsInt();
        assertTrue("el tiempo corta el pie de las cifras: " + text.getHeight() + " < "
                + (font.descent - font.ascent), text.getHeight() >= font.descent - font.ascent);
    }

    /** Un texto cabe si no hay «…» en ninguna de sus líneas. */
    private static void whole(View root, int id) {
        TextView text = root.findViewById(id);
        android.text.Layout layout = text.getLayout();
        for (int i = 0; i < layout.getLineCount(); i++) {
            assertEquals("«" + text.getText() + "» se corta", 0, layout.getEllipsisCount(i));
        }
    }

    /** Dónde acaba, en px, lo que se pinta de un glifo centrado en su zona (− o +). */
    private Rect glyph(View root, int id) {
        TextView zone = root.findViewById(id);
        Rect box = at(root, id);
        int half = Math.round(zone.getPaint().measureText(zone.getText().toString()) / 2f);
        return new Rect(box.centerX() - half, box.top, box.centerX() + half, box.bottom);
    }

    // --- Sesión caducada -----------------------------------------------------

    @Test
    public void sessionExpiredFitsWithItsOutlinedButton() throws Exception {
        store.markExpired();
        View root = large();

        Rect button = at(root, R.id.widget_reopen);
        near("alto de Abrir Fitit", 44, dp(button.height()));
        assertTrue("se sale por abajo", dp(button.bottom) <= 200 - 14 + 0.5f);
        assertEquals(2, ((TextView) root.findViewById(R.id.widget_expired_body)).getLineCount());
        WidgetRender.save(root, WALL_LIGHT, "4x2-caducada-claro");

        View narrow = xiaomi();
        whole(narrow, R.id.widget_expired_body);
        assertTrue(at(narrow, R.id.widget_reopen).bottom <= narrow.getHeight());
        WidgetRender.save(narrow, WALL_LIGHT, "3x2-caducada-claro");

        View small = fourByOne();
        near("alto de Abrir", 44, dp(at(small, R.id.widget_reopen).height()));
        WidgetRender.save(small, WALL_LIGHT, "4x1-caducada-claro");
    }

    @Test
    @Config(qualifiers = "+night")
    public void sessionExpiredInTheDark() throws Exception {
        store.markExpired();
        WidgetRender.save(large(), WALL_DARK, "4x2-caducada-oscuro");
    }

    // --- Las pestañas ------------------------------------------------------------

    private void summary(boolean goal, int steps) throws Exception {
        String today = java.time.LocalDate.now().toString();
        String twoDaysAgo = java.time.LocalDate.now().minusDays(2).toString();
        String foodToday = IdleSummary.foodDay(java.time.LocalDateTime.now()).toString();
        store.mergeSummary(new JSONObject()
                .put("lastWorkout", new JSONObject().put("date", twoDaysAgo)
                        .put("groups", new org.json.JSONArray().put("Cuádriceps").put("Core")))
                .put("steps", new JSONObject().put("date", today).put("today", steps).put("weekAverage", 7910))
                .put("stepsGoal", goal ? (Object) 10000 : JSONObject.NULL)
                .put("food", new JSONObject().put("date", foodToday).put("protein", 118)
                        .put("targetProtein", 202).put("kcal", 1460).put("targetKcal", 2569)));
    }

    private View idle(String tab, float width, float height) throws Exception {
        store.setIdleTab(tab);
        return placed(width < 300 ? SessionWidget3x2.class : SessionWidget4x2.class, width, height);
    }

    /** Las pestañas: 40 dp a la vista, 44 de toque metidos en el margen, 18 entre ellas. */
    private void tabs(View root) {
        Rect steps = at(root, R.id.widget_tab_steps);
        near("toque de la pestaña", 44, dp(steps.height()));
        near("arriba del todo: invade el margen de 4", 0, dp(steps.top));
        Rect stepsText = at(root, R.id.widget_tab_steps_label);
        near("el texto, a 16 del borde", 16, dp(stepsText.left));
        near("18 dp entre pestañas", 18, dp(at(root, R.id.widget_tab_food_label).left - stepsText.right));
        assertTrue("toque de 44 a lo ancho", dp(steps.width()) >= 44 - 0.5f);
        near("pestañas a 13sp", 13, sp(root, R.id.widget_tab_steps_label));
        Rect line = at(root, R.id.widget_tab_steps_line);
        near("subrayado de 2", 2, dp(line.height()));
        near("subrayado del ancho del texto", dp(stepsText.width()), dp(line.width()));
        Rect rule = at(root, R.id.widget_tabs_rule);
        near("filete de 1", 1, dp(rule.height()));
        near("filete debajo de la fila de 40", 44, dp(rule.top));
    }

    /** El mismo hueco entre el filete, cada bloque y el borde de abajo. */
    private void evenly(View root, int... blocks) {
        int last = at(root, R.id.widget_tabs_rule).bottom;
        float first = -1;
        for (int id : blocks) {
            Rect block = at(root, id);
            float gap = dp(block.top - last);
            if (first < 0) first = gap;
            near("hueco antes de " + context.getResources().getResourceEntryName(id), first, gap);
            last = block.bottom;
        }
        near("hueco hasta el borde", first, dp(root.getHeight() - last));
    }

    @Test
    public void pasosTabSpreadsItsAirEvenly() throws Exception {
        summary(true, 8432);
        View root = idle("STEPS", 358, 200);

        tabs(root);
        assertEquals(context.getColor(R.color.widget_text),
                ((TextView) root.findViewById(R.id.widget_tab_steps_label)).getCurrentTextColor());
        assertEquals(context.getColor(R.color.widget_muted),
                ((TextView) root.findViewById(R.id.widget_tab_food_label)).getCurrentTextColor());
        near("cifra a 44sp", 44, sp(root, R.id.widget_steps));
        uncut(root, R.id.widget_steps);
        // «faltan 1.568» 10 dp detrás, a la línea base de la cifra.
        Rect number = at(root, R.id.widget_steps);
        Rect left = at(root, R.id.widget_steps_left);
        near("10 dp detrás", 10, dp(at(root, R.id.widget_steps_left_line).left - number.right));
        TextView big = root.findViewById(R.id.widget_steps);
        TextView small = root.findViewById(R.id.widget_steps_left);
        near("misma línea base", dp(number.top + big.getBaseline()), dp(left.top + small.getBaseline()));
        near("barra de 6", 6, dp(at(root, R.id.widget_steps_bar).height()));
        near("media a 12sp", 12, sp(root, R.id.widget_steps_week));
        evenly(root, R.id.widget_steps_line, R.id.widget_steps_bar, R.id.widget_steps_week_line);
        WidgetRender.save(root, WALL_LIGHT, "4x2-pasos-claro");
    }

    @Test
    public void pasosWithNoGoalOrTheGoalMet() throws Exception {
        summary(false, 8432);
        View noGoal = idle("STEPS", 358, 200);
        assertFalse(shown(noGoal, R.id.widget_steps_bar));
        assertFalse(shown(noGoal, R.id.widget_steps_left_line));
        evenly(noGoal, R.id.widget_steps_line, R.id.widget_steps_week_line);
        WidgetRender.save(noGoal, WALL_LIGHT, "4x2-pasos-sin-objetivo-claro");

        summary(true, 12000);
        View met = idle("STEPS", 358, 200);
        assertTrue(shown(met, R.id.widget_steps_bar));
        assertFalse(shown(met, R.id.widget_steps_left_line));
        WidgetRender.save(met, WALL_LIGHT, "4x2-pasos-cumplido-claro");
    }

    @Test
    public void comidaTabHasRingsOfOneHundredThirtySix() throws Exception {
        summary(true, 8432);
        View root = idle("FOOD", 358, 200);

        Rect rings = at(root, R.id.widget_food_rings);
        near("anillos de 136", 136, dp(rings.width()));
        near("redondos", dp(rings.width()), dp(rings.height()));
        near("a la derecha, en el margen", 358 - 16, dp(rings.right));
        // Una sola fila: el mismo aire arriba y abajo.
        Rect rule = at(root, R.id.widget_tabs_rule);
        near("centrados", dp(rings.top - rule.bottom), dp(root.getHeight() - rings.bottom));
        // «118/202 G» y «1460/2569 KCAL»: 24, 15 y 11sp, a la misma línea base.
        near("cifra a 24sp", 24, sp(root, R.id.widget_food_protein));
        near("objetivo a 15sp", 15, sp(root, R.id.widget_food_protein_target));
        near("unidad a 11sp", 11, sp(root, R.id.widget_food_protein_unit));
        assertTrue(shown(root, R.id.widget_food_kcal_unit));
        whole(root, R.id.widget_food_kcal);
        whole(root, R.id.widget_food_kcal_target);
        whole(root, R.id.widget_food_kcal_unit);
        assertTrue("las cifras pisan los anillos", at(root, R.id.widget_food_kcal_unit).right <= rings.left);
        near("14 dp entre bloques", 14, dp(at(root, R.id.widget_food_kcal_group).top
                - at(root, R.id.widget_food_protein_line).bottom));
        WidgetRender.save(root, WALL_LIGHT, "4x2-comida-claro");
    }

    @Test
    public void comidaInTheUsersThreeByTwo() throws Exception {
        summary(true, 8432);
        View root = idle("FOOD", 253, 176);

        Rect rings = at(root, R.id.widget_food_rings);
        assertTrue("anillo de " + dp(rings.width()), dp(rings.width()) >= FoodRings.MIN_DP - 0.5f);
        assertTrue("los anillos se salen por abajo", rings.bottom <= root.getHeight());
        assertTrue("los anillos pisan el filete", rings.top >= at(root, R.id.widget_tabs_rule).bottom);
        // Aquí « G» y « KCAL» no caben: la unidad la dice el sello.
        assertFalse(shown(root, R.id.widget_food_kcal_unit));
        whole(root, R.id.widget_food_kcal_target);
        assertTrue("las cifras pisan los anillos", at(root, R.id.widget_food_kcal_target).right <= rings.left);
        tabs(root);
        WidgetRender.save(root, WALL_LIGHT, "3x2-comida-claro");
    }

    @Test
    @Config(qualifiers = "+night")
    public void comidaInTheDarkAndClosed() throws Exception {
        summary(true, 8432);
        WidgetRender.save(idle("FOOD", 358, 200), WALL_DARK, "4x2-comida-oscuro");
        WidgetRender.save(idle("FOOD", 253, 176), WALL_DARK, "3x2-comida-oscuro");

        store.mergeSummary(new JSONObject().put("food", new JSONObject()
                .put("date", IdleSummary.foodDay(java.time.LocalDateTime.now()).toString())
                .put("protein", 205).put("targetProtein", 202).put("kcal", 2769).put("targetKcal", 2569)));
        View closed = idle("FOOD", 358, 200);
        assertEquals(context.getColor(R.color.widget_pr),
                ((TextView) closed.findViewById(R.id.widget_food_protein)).getCurrentTextColor());
        WidgetRender.save(closed, WALL_DARK, "4x2-comida-cerrado-oscuro");
    }

    @Test
    public void entrenoTabIsDaysSinceAndTheButton() throws Exception {
        summary(true, 8432);
        View root = idle("START", 358, 200);

        near("número a 40sp", 40, sp(root, R.id.widget_train_days));
        near("«días» a 15sp", 15, sp(root, R.id.widget_train_unit));
        Rect stripe1 = at(root, R.id.widget_train_stripe_1);
        Rect stripe2 = at(root, R.id.widget_train_stripe_2);
        near("franja de 4", 4, dp(stripe1.width()));
        near("dos mitades", dp(stripe1.height()), dp(stripe2.height()));
        near("la franja, del alto del bloque", dp(at(root, R.id.widget_train).height()),
                dp(stripe2.bottom - stripe1.top));
        near("12 dp a la derecha", 12, dp(at(root, R.id.widget_train_days).left - stripe1.right));
        near("6 dp debajo", 6, dp(at(root, R.id.widget_train_since).top
                - at(root, R.id.widget_train_days).bottom));
        Rect button = at(root, R.id.widget_start);
        near("botón de 44", 44, dp(button.height()));
        near("a lo ancho", 358 - 32, dp(button.width()));
        evenly(root, R.id.widget_train, R.id.widget_start);
        WidgetRender.save(root, WALL_LIGHT, "4x2-entreno-claro");
    }

    @Test
    @Config(qualifiers = "+night")
    public void theTabsInTheDark() throws Exception {
        summary(true, 8432);
        WidgetRender.save(idle("STEPS", 358, 200), WALL_DARK, "4x2-pasos-oscuro");
        WidgetRender.save(idle("START", 358, 200), WALL_DARK, "4x2-entreno-oscuro");
        WidgetRender.save(idle("STEPS", 253, 176), WALL_DARK, "3x2-pasos-oscuro");
        WidgetRender.save(idle("START", 253, 176), WALL_DARK, "3x2-entreno-oscuro");
    }

    @Test
    public void theThreeTabsFitTheUsersThreeByTwo() throws Exception {
        summary(true, 8432);

        View steps = idle("STEPS", 253, 176);
        tabs(steps);
        whole(steps, R.id.widget_steps);
        assertTrue(at(steps, R.id.widget_steps_left_line).right <= steps.getWidth()
                - WidgetRender.px(context, 16));
        assertTrue(at(steps, R.id.widget_steps_week_line).bottom <= steps.getHeight());
        evenly(steps, R.id.widget_steps_line, R.id.widget_steps_bar, R.id.widget_steps_week_line);
        WidgetRender.save(steps, WALL_LIGHT, "3x2-pasos-claro");

        View train = idle("START", 253, 176);
        // «desde el último · Cuádriceps · Core» no cabe en 253 dp: se nombra el
        // grupo principal entero, y la franja sigue partida en los dos colores.
        whole(train, R.id.widget_train_groups);
        assertEquals("Cuádriceps", ((TextView) train.findViewById(R.id.widget_train_groups)).getText().toString());
        assertTrue(shown(train, R.id.widget_train_stripe_2));
        assertTrue(at(train, R.id.widget_start).bottom <= train.getHeight());
        evenly(train, R.id.widget_train, R.id.widget_start);
        WidgetRender.save(train, WALL_LIGHT, "3x2-entreno-claro");
    }
}
