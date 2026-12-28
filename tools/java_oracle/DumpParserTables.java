import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.io.*;
import org.gbif.nameparser.api.NomCode;
import org.gbif.nameparser.api.Rank;
import org.gbif.nameparser.util.RankUtils;
import org.gbif.nameparser.util.UnicodeUtils;

/**
 * Dumps the GBIF name-parser (name-parser 3.8.5, Apache-2.0) tables that
 * bdq_qc.sciname._gbif_data is generated from, as text lines on stdout:
 *   R name|marker|flags... (rank table), M map|key=RANK ... (ordered marker maps),
 *   S code|suffix=RANK ... (name suffix maps), H cp=cp (homoglyphs), Y cp (hyphen homoglyphs),
 *   L ending (latin endings), B epithet (blacklisted epithets).
 * Run with the sci_name_qc executable jar on the class path; see README.md.
 */
public class DumpParserTables {
    static void map(String tag, String name, Map<String, Rank> m) {
        StringBuilder sb = new StringBuilder(tag + " " + name + "|");
        for (Map.Entry<String, Rank> e : m.entrySet()) sb.append(e.getKey()).append("=").append(e.getValue().name()).append(" ");
        System.out.println(sb.toString().trim());
    }

    @SuppressWarnings("unchecked")
    public static void main(String[] args) throws Exception {
        System.out.println("A " + RankUtils.ALPHA_DELTA);
        for (Rank r : Rank.values()) {
            NomCode code = r.isRestrictedToCode();
            System.out.println("R " + r.name() + "|" + r.getMarker() + "|" + r.isSupraspecific() + "|" + r.isSpeciesOrBelow()
                + "|" + r.isInfragenericStrictly() + "|" + r.isInfrageneric() + "|" + r.isInfraspecific() + "|" + r.isInfrasubspecific()
                + "|" + r.isUncomparable() + "|" + r.otherOrUnranked() + "|" + r.isCultivarRank() + "|" + (code == null ? "" : code.name()));
        }
        map("M", "ALL", RankUtils.RANK_MARKER_MAP);
        map("M", "INFRASPECIFIC", RankUtils.RANK_MARKER_MAP_INFRASPECIFIC);
        map("M", "INFRAGENERIC", RankUtils.RANK_MARKER_MAP_INFRAGENERIC);
        map("M", "SUPRAGENERIC", RankUtils.RANK_MARKER_MAP_SUPRAGENERIC);
        map("M", "FAMILY_GROUP", RankUtils.RANK_MARKER_MAP_FAMILY_GROUP);
        StringBuilder sb = new StringBuilder("N ");
        for (Rank r : RankUtils.INFRASUBSPECIFIC_MICROBIAL_RANKS) sb.append(r.name()).append("=").append(r.getMarker()).append(" ");
        System.out.println(sb.toString().trim());
        for (Map.Entry<NomCode, Map<String, Rank>> e : RankUtils.SUFFICES_RANK_MAP.entrySet()) map("S", e.getKey().name(), e.getValue());
        Field g = RankUtils.class.getDeclaredField("GLOBAL_SUFFICES_RANK_MAP");
        g.setAccessible(true);
        map("S", "GLOBAL", (Map<String, Rank>) g.get(null));
        Field h = UnicodeUtils.class.getDeclaredField("HOMOGLYHPS");
        h.setAccessible(true);
        TreeMap<Integer, Character> homoglyphs = new TreeMap<>((Map<Integer, Character>) h.get(null));
        for (Map.Entry<Integer, Character> e : homoglyphs.entrySet()) System.out.println("H " + e.getKey() + " " + (int) e.getValue());
        Field y = UnicodeUtils.class.getDeclaredField("HYPHEN_HOMOGLYHPS");
        y.setAccessible(true);
        for (Integer i : new TreeSet<>((Collection<Integer>) y.get(null))) System.out.println("Y " + i);
        for (String res : new String[]{"latin-endings.txt", "blacklist-epithets.txt"}) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(
                    RankUtils.class.getResourceAsStream("/nameparser/" + res), StandardCharsets.UTF_8))) {
                TreeSet<String> lines = new TreeSet<>();
                br.lines().forEach(lines::add);
                for (String l : lines) System.out.println((res.startsWith("latin") ? "L " : "B ") + l);
            }
        }
    }
}
