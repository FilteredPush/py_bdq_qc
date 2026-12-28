import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.filteredpush.qc.sciname.DwCSciNameDQ;
import org.gbif.nameparser.NameParserGBIF;
import org.gbif.nameparser.api.NameParser;
import org.gbif.nameparser.api.ParsedName;
import org.gbif.nameparser.api.Rank;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.ComplianceValue;

/**
 * Java oracle for the Step 10 NAME Tests: reads one JSON object per line
 * ({"op": ..., "args": [...]}) from stdin, writes {"op", "args", "java": [state, value]}.
 * Ops: ID (VALIDATION_SCIENTIFICNAMEID_COMPLETE), POLY (VALIDATION_POLYNOMIAL_CONSISTENT),
 * PARSE (the GBIF name parser fields the polynomial Test consults).
 * Build and run: see tools/java_oracle/README.md.
 */
public class NameOracle {
    @SuppressWarnings("unchecked")
    public static void main(String[] argv) throws Exception {
        PrintStream out = new PrintStream(System.out, false, "UTF-8");
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        JSONParser parser = new JSONParser();
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) continue;
            JSONObject row = (JSONObject) parser.parse(line);
            String op = (String) row.get("op");
            JSONArray args = (JSONArray) row.get("args");
            String[] a = new String[args.size()];
            for (int i = 0; i < a.length; i++) a[i] = (String) args.get(i);
            JSONArray java = new JSONArray();
            try {
                if (op.equals("ID")) {
                    DQResponse<ComplianceValue> r = DwCSciNameDQ.validationScientificnameidComplete(a[0]);
                    java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                    java.add(r.getValue() == null ? null : ((ComplianceValue) r.getValue()).getLabel());
                } else if (op.equals("POLY")) {
                    DQResponse<ComplianceValue> r = DwCSciNameDQ.validationPolynomialConsistent(a[0], a[1], a[2], a[3]);
                    java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                    java.add(r.getValue() == null ? null : ((ComplianceValue) r.getValue()).getLabel());
                } else if (op.equals("PARSE")) {
                    NameParser np = new NameParserGBIF();
                    try {
                        ParsedName p = np.parse(a[0], Rank.UNRANKED, null);
                        java.add("PARSED");
                        java.add(p.getGenus());
                        java.add(p.getSpecificEpithet());
                        java.add(p.getInfraspecificEpithet());
                        java.add(p.getUninomial());
                        java.add(p.getRank().toString());
                    } catch (Exception e) {
                        java.add("UNPARSABLE");
                    } finally {
                        np.close();
                    }
                }
            } catch (Throwable t) {
                java.clear();
                java.add("EXCEPTION");
                java.add(t.getClass().getSimpleName());
            }
            JSONObject res = new JSONObject();
            res.put("op", op);
            res.put("args", args);
            res.put("java", java);
            out.println(res.toJSONString());
        }
        out.flush();
    }
}
