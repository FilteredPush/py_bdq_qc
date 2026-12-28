import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.regex.Pattern;

/**
 * Prints the static regular expressions of the shaded GBIF name parser's ParsingJob
 * (name-parser 3.8.5, Apache-2.0), one per line: "P NAME flags=N = regex".
 * Input of tools/gen_gbif_data.py together with DumpParserTables.
 */
public class DumpParserPatterns {
    public static void main(String[] args) throws Exception {
        Class<?> c = Class.forName("org.gbif.nameparser.ParsingJob");
        for (Field f : c.getDeclaredFields()) {
            if (!Modifier.isStatic(f.getModifiers())) continue;
            f.setAccessible(true);
            Object v = f.get(null);
            if (v instanceof Pattern p) System.out.println("P " + f.getName() + " flags=" + p.flags() + " = " + p.pattern());
        }
    }
}
